# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError
import base64
import io
import csv
from datetime import datetime


class ManualStockImportLogLineExportWizard(models.TransientModel):
    """Wizard para exportar líneas de historial de importación a CSV filtrado por estado."""
    _name = 'manual.stock.import.log.line.export.wizard'
    _description = 'Exportar líneas de historial a CSV'

    log_id = fields.Many2one(
        'manual.stock.import.log', string='Importación',
        help='Si se deja vacío, se exportan las líneas de todas las importaciones.')
    import_state = fields.Selection(
        [('draft', 'Borrador'), ('done', 'Completado'), ('cancelled', 'Cancelado')],
        string='Estado de importación',
        help='Filtrar líneas por el estado de su importación.')
    line_status = fields.Selection(
        [('valid', 'Válida'), ('not_found', 'No encontrada'), ('error', 'Error'), ('applied', 'Aplicada')],
        string='Estado de línea',
        default='not_found',
        help='Filtrar líneas por su estado individual.')
    applied = fields.Selection(
        [('true', 'Solo aplicadas'), ('false', 'Solo no aplicadas')],
        string='Aplicada',
        help='Filtrar líneas según si fueron aplicadas o no.')

    # Campos (columnas) a exportar
    export_line_number = fields.Boolean(string='Línea #', default=False)
    export_key_value = fields.Boolean(string='Referencia', default=True)
    export_product = fields.Boolean(string='Producto', default=False)
    export_current_stock = fields.Boolean(string='Stock actual', default=False)
    export_new_stock = fields.Boolean(string='Stock nuevo', default=True)
    export_difference = fields.Boolean(string='Diferencia', default=False)
    export_status = fields.Boolean(string='Estado', default=False)
    export_applied = fields.Boolean(string='Aplicada', default=False)
    export_notes = fields.Boolean(string='Notas', default=False)

    file_data = fields.Binary(string='Archivo CSV', readonly=True, attachment=False)
    file_name = fields.Char(string='Nombre de archivo', readonly=True)

    def _build_domain(self):
        domain = []
        if self.log_id:
            domain.append(('log_id', '=', self.log_id.id))
        if self.import_state:
            domain.append(('log_id.state', '=', self.import_state))
        if self.line_status:
            domain.append(('status', '=', self.line_status))
        if self.applied == 'true':
            domain.append(('applied', '=', True))
        elif self.applied == 'false':
            domain.append(('applied', '=', False))
        return domain

    def _selected_columns(self):
        """Devuelve la lista de columnas seleccionadas como pares (encabezado, función de valor)."""
        status_dict = dict(self.env['manual.stock.import.log.line']._fields['status'].selection)
        candidates = [
            ('export_line_number', 'Línea', lambda l: l.line_number or ''),
            ('export_key_value', 'Referencia', lambda l: l.key_value or ''),
            ('export_product', 'Producto', lambda l: l.product_id.name or ''),
            ('export_current_stock', 'Stock actual', lambda l: l.current_stock or 0.0),
            ('export_new_stock', 'Stock nuevo', lambda l: l.new_stock or 0.0),
            ('export_difference', 'Diferencia', lambda l: l.difference or 0.0),
            ('export_status', 'Estado', lambda l: status_dict.get(l.status, l.status)),
            ('export_applied', 'Aplicada', lambda l: 'Sí' if l.applied else 'No'),
            ('export_notes', 'Notas', lambda l: l.notes or ''),
        ]
        return [(header, getter) for field_name, header, getter in candidates if self[field_name]]

    def _generate_csv(self, lines):
        columns = self._selected_columns()
        if not columns:
            raise UserError(_('Seleccione al menos un campo para exportar.'))
        output = io.StringIO()
        output.write('\ufeff')  # BOM para Excel (UTF-8)
        writer = csv.writer(output, delimiter=';', quoting=csv.QUOTE_MINIMAL)
        writer.writerow([header for header, _ in columns])
        for line in lines:
            writer.writerow([getter(line) for _, getter in columns])
        return output.getvalue()

    def action_export_csv(self):
        self.ensure_one()
        domain = self._build_domain()
        lines = self.env['manual.stock.import.log.line'].search(domain, order='log_id, line_number')
        if not lines:
            raise UserError(_('No se encontraron líneas con los filtros seleccionados.'))
        csv_content = self._generate_csv(lines)
        data = base64.b64encode(csv_content.encode('utf-8'))
        log_ref = self.log_id.name.replace('/', '-') if self.log_id else 'todas'
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        file_name = f'lineas_importacion_{log_ref}_{stamp}.csv'
        attachment = self.env['ir.attachment'].create({
            'name': file_name,
            'type': 'binary',
            'datas': data,
            'res_model': self._name,
            'res_id': self.id,
            'mimetype': 'text/csv',
        })
        self.write({
            'file_data': data,
            'file_name': file_name,
        })
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'new',
        }