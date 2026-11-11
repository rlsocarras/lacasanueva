# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase

# Los tests usan el año 2099 para aislarse de las facturas
# preexistentes en la base de datos (rango sin facturación real).
ANIO_PRUEBAS = 2099


class TestFinanceBalanceAnalysis(TransactionCase):
    """Pruebas de los datos que alimentan los gráficos del dashboard."""

    def setUp(self):
        super().setUp()
        self.analysis = self.env['finance.balance.analysis']
        self.employee = self.env['hr.employee'].search([], limit=1)
        if not self.employee:
            self.employee = self.env['hr.employee'].create({'name': 'Empleado prueba LCN'})
        self.expense_product = self.env['product.product'].search([('can_be_expensed', '=', True)], limit=1)
        if not self.expense_product:
            self.expense_product = self.env['product.product'].create({
                'name': 'Gasto prueba LCN',
                'can_be_expensed': True,
                'type': 'service',
            })

    def _crear_pedido_venta(self, fecha, importe, state='sale'):
        order = self.env['sale.order'].create({
            'partner_id': self.env.ref('base.res_partner_1').id,
            'date_order': fecha,
            'order_line': [(0, 0, {
                'name': 'Venta prueba',
                'product_uom_qty': 1,
                'price_unit': importe,
            })],
        })
        if state and state != 'draft':
            order.write({'state': state})
        return order

    def _crear_pedido_compra(self, fecha, importe, state='purchase'):
        product = self.env['product.product'].search([('purchase_ok', '=', True)], limit=1)
        if not product:
            product = self.env['product.product'].create({'name': 'Compra prueba', 'purchase_ok': True, 'type': 'consu'})
        order = self.env['purchase.order'].create({
            'partner_id': self.env.ref('base.res_partner_1').id,
            'date_order': fecha,
            'order_line': [(0, 0, {
                'name': 'Compra prueba',
                'product_id': product.id,
                'product_qty': 1,
                'price_unit': importe,
                'date_planned': fecha,
            })],
        })
        if state and state != 'draft':
            order.write({'state': state})
        return order

    def _crear_gasto(self, fecha, importe, state='approved'):
        expense = self.env['hr.expense'].create({
            'name': 'Gasto prueba',
            'employee_id': self.employee.id,
            'product_id': self.expense_product.id,
            'total_amount_currency': importe,
            'date': fecha,
            'company_id': self.env.company.id,
        })
        expense.state = state
        return expense

    # ------------------------------------------------------------------
    # Totales (gráfico de barras)
    # ------------------------------------------------------------------

    def test_totales_ventas_compras_gastos_ganancia(self):
        self._crear_pedido_venta(f'{ANIO_PRUEBAS}-08-10 00:00:00', 1000.0)
        self._crear_pedido_venta(f'{ANIO_PRUEBAS}-08-20 00:00:00', 500.0)
        self._crear_pedido_compra(f'{ANIO_PRUEBAS}-08-15 00:00:00', 400.0)
        self._crear_gasto(f'{ANIO_PRUEBAS}-08-18', 300.0, state='approved')
        self._crear_gasto(f'{ANIO_PRUEBAS}-08-22', 200.0, state='done')

        resultado = self.analysis.get_balance_data(f'{ANIO_PRUEBAS}-08-01', f'{ANIO_PRUEBAS}-08-31')

        self.assertAlmostEqual(resultado['sales'], 1500.0)
        self.assertAlmostEqual(resultado['purchases'], 400.0)
        self.assertAlmostEqual(resultado['expenses'], 500.0)
        self.assertAlmostEqual(resultado['profit'], 600.0)

    def test_gastos_no_aprobados_no_se_cuentan(self):
        self._crear_gasto(f'{ANIO_PRUEBAS}-08-10', 900.0, state='draft')
        self._crear_gasto(f'{ANIO_PRUEBAS}-08-11', 300.0, state='reported')
        self._crear_gasto(f'{ANIO_PRUEBAS}-08-12', 200.0, state='submitted')
        self._crear_gasto(f'{ANIO_PRUEBAS}-08-13', 100.0, state='refused')
        self._crear_gasto(f'{ANIO_PRUEBAS}-08-14', 250.0, state='approved')

        resultado = self.analysis.get_balance_data(f'{ANIO_PRUEBAS}-08-01', f'{ANIO_PRUEBAS}-08-31')

        self.assertAlmostEqual(resultado['expenses'], 250.0)
        self.assertEqual(resultado['expenses_series'], [250.0])

    def test_rango_de_fechas_limita_los_resultados(self):
        self._crear_gasto(f'{ANIO_PRUEBAS}-07-31', 100.0)
        self._crear_gasto(f'{ANIO_PRUEBAS}-08-01', 200.0)
        self._crear_gasto(f'{ANIO_PRUEBAS}-08-31', 300.0)
        self._crear_gasto(f'{ANIO_PRUEBAS}-09-01', 400.0)

        resultado = self.analysis.get_balance_data(f'{ANIO_PRUEBAS}-08-01', f'{ANIO_PRUEBAS}-08-31')

        self.assertAlmostEqual(resultado['expenses'], 500.0)
        self.assertEqual(resultado['labels'], [f'{ANIO_PRUEBAS}-08'])
        self.assertEqual(resultado['expenses_series'], [500.0])

    # ------------------------------------------------------------------
    # Series mensuales (gráfico lineal)
    # ------------------------------------------------------------------

    def test_serie_mensual_con_varios_meses(self):
        self._crear_pedido_venta(f'{ANIO_PRUEBAS}-07-05 00:00:00', 300.0)
        self._crear_pedido_venta(f'{ANIO_PRUEBAS}-08-12 00:00:00', 700.0)
        self._crear_pedido_compra(f'{ANIO_PRUEBAS}-08-25 00:00:00', 200.0)
        self._crear_gasto(f'{ANIO_PRUEBAS}-07-20', 50.0)
        self._crear_gasto(f'{ANIO_PRUEBAS}-09-10', 75.0)

        resultado = self.analysis.get_balance_data(f'{ANIO_PRUEBAS}-07-01', f'{ANIO_PRUEBAS}-09-30')

        self.assertEqual(resultado['labels'], [f'{ANIO_PRUEBAS}-07', f'{ANIO_PRUEBAS}-08', f'{ANIO_PRUEBAS}-09'])
        self.assertEqual(resultado['sales_series'], [300.0, 700.0, 0.0])
        self.assertEqual(resultado['purchases_series'], [0.0, 200.0, 0.0])
        self.assertEqual(resultado['expenses_series'], [50.0, 0.0, 75.0])

    def test_meses_sin_datos_se_rellenan_con_cero(self):
        self._crear_gasto(f'{ANIO_PRUEBAS}-01-10', 100.0)

        resultado = self.analysis.get_balance_data(f'{ANIO_PRUEBAS}-01-01', f'{ANIO_PRUEBAS}-03-31')

        self.assertEqual(resultado['labels'], [f'{ANIO_PRUEBAS}-01', f'{ANIO_PRUEBAS}-02', f'{ANIO_PRUEBAS}-03'])
        self.assertEqual(resultado['sales_series'], [0.0, 0.0, 0.0])
        self.assertEqual(resultado['purchases_series'], [0.0, 0.0, 0.0])
        self.assertEqual(resultado['expenses_series'], [100.0, 0.0, 0.0])

    def test_serie_vacia_sin_datos(self):
        resultado = self.analysis.get_balance_data(f'{ANIO_PRUEBAS}-08-01', f'{ANIO_PRUEBAS}-08-31')

        self.assertEqual(resultado['labels'], [f'{ANIO_PRUEBAS}-08'])
        self.assertEqual(resultado['sales_series'], [0.0])
        self.assertEqual(resultado['purchases_series'], [0.0])
        self.assertEqual(resultado['expenses_series'], [0.0])
        self.assertAlmostEqual(resultado['expenses'], 0.0)
        self.assertAlmostEqual(resultado['profit'], 0.0)

    def test_etiquetas_y_series_tienen_la_misma_longitud(self):
        self._crear_gasto(f'{ANIO_PRUEBAS}-05-01', 50.0)

        resultado = self.analysis.get_balance_data(f'{ANIO_PRUEBAS}-05-01', f'{ANIO_PRUEBAS}-06-30')

        self.assertEqual(len(resultado['labels']), len(resultado['sales_series']))
        self.assertEqual(len(resultado['labels']), len(resultado['purchases_series']))
        self.assertEqual(len(resultado['labels']), len(resultado['expenses_series']))

