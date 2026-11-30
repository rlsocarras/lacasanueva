# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError
import base64
import io
import csv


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
        help='Filtrar líneas por su estado individual.')
    applied = fields.Selection(
        [('true', 'Solo aplicadas'), ('false', 'Solo no aplicadas')],
        string='Aplicada',
        help='Filtrar líneas según si fueron aplicadas o no.')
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

    def _generate_csv(self, lines):
        output = io.StringIO()
        output.write('\ufeff')  # BOM para Excel (UTF-8)
        writer = csv.writer(output, delimiter=';', quoting=csv.QUOTE_MINIMAL)
        header = [
            'Línea',
            'Referencia',
            'Producto',
            'Stock actual',
            'Stock nuevo',
            'Diferencia',
            'Estado',
            'Aplicada',
            'Notas',
        ]
        writer.writerow(header)
        for line in lines:
            writer.writerow([
                line.line_number or '',
                line.key_value or '',
                line.product_id.name or '',
                line.current_stock or 0.0,
                line.new_stock or 0.0,
                line.difference or 0.0,
                dict(self.env['manual.stock.import.log.line']._fields['status'].selection).get(line.status, line.status),
                'Sí' if line.applied else 'No',
                line.notes or '',
            ])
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
        from datetime import datetime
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
