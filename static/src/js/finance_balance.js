/** @odoo-module **/
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { loadJS } from "@web/core/assets";
import { Component, useState, onWillStart, useRef, onMounted } from "@odoo/owl";

export class FinanceBalanceDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.chartRef = useRef("chart");
        this.chartLineRef = useRef("chartLine");
        this.chart = null;
        this.chartLine = null;
        
        this.state = useState({
            filterType: 'month',
            year: new Date().getFullYear(),
            month: new Date().getMonth() + 1,
            quarter: Math.floor(new Date().getMonth() / 3) + 1,
            dateFrom: '',
            dateTo: '',
            specificDate: '',
            chartData: { sales: 0, purchases: 0, expenses: 0, profit: 0 },
            lineData: { labels: [], sales: [], purchases: [], expenses: [] },
            loading: true,
            error: null,
            searchPanelCollapsed: false,
            activeReport: 'balance',
            selectedCategories: ['sales', 'purchases', 'expenses'],
        });
        
        this.formatCurrency = (value) => {
            return (value || 0).toFixed(2);
        };
        
        this.formatAbsCurrency = (value) => {
            return Math.abs(value || 0).toFixed(2);
        };
        
        this.isProfit = () => {
            return (this.state.chartData.profit || 0) >= 0;
        };

        this.hasCostCategory = () => {
            const cats = this.state.selectedCategories || [];
            return cats.some(c => ['purchases', 'expenses', 'purchases_expenses'].includes(c));
        };
        
        this.onFilterChange = async (ev) => {
            this.state.filterType = ev.target.value;
            await this.loadData();
        };
        
        this.onApplyFilter = async () => {
            await this.loadData();
        };

        this.setActiveReport = (reportId) => {
            if (this.state.activeReport !== reportId) {
                this.state.activeReport = reportId;
            }
        };

        this.setCategories = (categories) => {
            this.state.selectedCategories = [...categories];
            setTimeout(() => this.renderChart(), 50);
        };

        this.toggleCategory = (category) => {
            let cats = [...this.state.selectedCategories];
            const idx = cats.indexOf(category);
            if (idx >= 0) {
                cats.splice(idx, 1);
            } else {
                if (category === 'purchases_expenses') {
                    cats = cats.filter(c => c !== 'purchases' && c !== 'expenses');
                } else if (category === 'purchases' || category === 'expenses') {
                    cats = cats.filter(c => c !== 'purchases_expenses');
                }
                cats.push(category);
            }
            this.state.selectedCategories = cats;
            setTimeout(() => this.renderChart(), 50);
        };

        this.toggleSearchPanel = () => {
            this.state.searchPanelCollapsed = !this.state.searchPanelCollapsed;
        };

        this.shareDashboard = async () => {
            const { dateFrom, dateTo } = this.getDateRange();
            const descripcion = `Balance de Compras y Ventas (${this.state.filterType}): ${dateFrom} → ${dateTo}`;
            try {
                if (navigator.clipboard) {
                    await navigator.clipboard.writeText(window.location.href);
                    this.notification.add("Enlace al reporte copiado al portapapeles", { type: "info" });
                } else {
                    this.notification.add(descripcion, { type: "info" });
                }
            } catch (error) {
                this.notification.add(descripcion, { type: "info" });
            }
        };
        
        onWillStart(async () => {
            await loadJS("/web/static/lib/Chart/Chart.js");
            await this.loadData();
        });
        
        onMounted(() => {
            this.renderChart();
        });
    }
    
    async loadData() {
        this.state.loading = true;
        this.state.error = null;
        
        try {
            const { dateFrom, dateTo } = this.getDateRange();

            if (dateFrom > dateTo) {
                this.notification.add("La fecha 'desde' no puede ser posterior a 'hasta'.", { type: "danger" });
                this.state.loading = false;
                return;
            }
            const result = await this.orm.call(
                "finance.balance.analysis",
                "get_balance_data",
                [dateFrom, dateTo]
            );
            
            this.state.chartData = {
                sales: result.sales || 0,
                purchases: result.purchases || 0,
                expenses: result.expenses || 0,
                profit: result.profit || 0,
            };

            this.state.lineData = {
                labels: result.labels || [],
                sales: result.sales_series || [],
                purchases: result.purchases_series || [],
                expenses: result.expenses_series || [],
            };
            
            setTimeout(() => this.renderChart(), 50);
            
        } catch (error) {
            console.error("Error al cargar datos:", error);
            this.state.error = error.message || "Error al cargar datos";
            this.state.chartData = { sales: 0, purchases: 0, expenses: 0, profit: 0 };
            this.state.lineData = { labels: [], sales: [], purchases: [], expenses: [] };
        } finally {
            this.state.loading = false;
        }
    }
    
    getDateRange() {
        const s = this.state;
        const pad = n => String(n).padStart(2, '0');
        let from, to;
        
        if (s.filterType === 'year') {
            from = `${s.year}-01-01`;
            to = `${s.year}-12-31`;
        } else if (s.filterType === 'month') {
            from = `${s.year}-${pad(s.month)}-01`;
            const lastDay = new Date(s.year, s.month, 0).getDate();
            to = `${s.year}-${pad(s.month)}-${pad(lastDay)}`;
        } else if (s.filterType === 'quarter') {
            const startMonth = (s.quarter - 1) * 3 + 1;
            const endMonth = startMonth + 2;
            from = `${s.year}-${pad(startMonth)}-01`;
            const lastDay = new Date(s.year, endMonth, 0).getDate();
            to = `${s.year}-${pad(endMonth)}-${pad(lastDay)}`;
        } else if (s.filterType === 'range') {
            from = s.dateFrom || `${s.year}-01-01`;
            to = s.dateTo || `${s.year}-12-31`;
        } else if (s.filterType === 'specific') {
            from = s.specificDate || `${s.year}-01-01`;
            to = s.specificDate || `${s.year}-12-31`;
        }
        
        return { dateFrom: from, dateTo: to };
    }
    
    renderChart() {
        const canvas = this.chartRef.el;
        if (!canvas) return;
        
        if (typeof Chart === 'undefined') {
            console.warn("[LCN] Chart.js aún no está cargado");
            return;
        }
        
        if (this.chart) {
            this.chart.destroy();
            this.chart = null;
        }
        
        const ctx = canvas.getContext('2d');
        const data = this.state.chartData;
        const selected = this.state.selectedCategories || [];

        const sales = data.sales || 0;
        const purchases = data.purchases || 0;
        const expenses = data.expenses || 0;
        const profit = data.profit || 0;

        const categoryDefs = {
            sales: { label: 'Ventas', value: sales, bg: '#7ba7cc', border: '#4f7da8' },
            purchases: { label: 'Compras', value: purchases, bg: '#d18bb0', border: '#c25f92' },
            expenses: { label: 'Gastos', value: expenses, bg: '#f0b775', border: '#d98f3b' },
            purchases_expenses: { 
                label: 'Compras + Gastos', 
                value: purchases + expenses, 
                bg: '#c478a0', 
                border: '#a05980' 
            },
        };

        const labels = [];
        const datasetData = [];
        const bgColors = [];
        const borderColors = [];

        const isSelected = (cat) => selected.includes(cat);
        const categoryOrder = ['sales', 'purchases_expenses', 'purchases', 'expenses'];
        
        categoryOrder.forEach(cat => {
            if (isSelected(cat)) {
                if (cat === 'purchases_expenses' || !(isSelected('purchases_expenses') && (cat === 'purchases' || cat === 'expenses'))) {
                    const d = categoryDefs[cat];
                    labels.push(d.label);
                    datasetData.push(d.value);
                    bgColors.push(d.bg);
                    borderColors.push(d.border);
                }
            }
        });

        // Mostrar ganancia/pérdida solo cuando se ven ventas y (compras o gastos o combinado)
        const hasSales = selected.includes('sales');
        const hasCosts = selected.some(c => ['purchases', 'expenses', 'purchases_expenses'].includes(c));
        if ((hasSales || hasCosts) && selected.length > 0) {
            labels.push('Ganancia/Pérdida');
            datasetData.push(profit);
            const profitColor = profit >= 0 ? '#8fbf9f' : '#e0988f';
            const profitBorder = profit >= 0 ? '#6fa383' : '#c47870';
            bgColors.push(profitColor);
            borderColors.push(profitBorder);
        }

        this.chart = new Chart(ctx, {
            type: 'bar',
            data: {
                labels: labels,
                datasets: [{
                    label: 'Monto',
                    data: datasetData,
                    backgroundColor: bgColors,
                    borderColor: borderColors,
                    borderWidth: 1,
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    title: {
                        display: true,
                        text: 'Balance Financiero',
                        font: { size: 16 }
                    }
                },
                scales: {
                    y: { beginAtZero: true }
                }
            }
        });

        this._renderLineChart();
    }

    _renderLineChart() {
        const canvas = this.chartLineRef.el;
        if (!canvas) return;

        if (typeof Chart === 'undefined') return;

        if (this.chartLine) {
            this.chartLine.destroy();
            this.chartLine = null;
        }

        const line = this.state.lineData;
        const labels = (line.labels || []).map(label => this.formatMonthLabel(label));
        const sales = line.sales || [];
        const purchases = line.purchases || [];
        const expenses = line.expenses || [];

        const ctx = canvas.getContext('2d');

        const altura = canvas.height || 450;
        const gradientSales = ctx.createLinearGradient(0, 0, 0, altura);
        gradientSales.addColorStop(0, 'rgba(123, 167, 204, 0.55)');
        gradientSales.addColorStop(1, 'rgba(123, 167, 204, 0.05)');

        const gradientPurchases = ctx.createLinearGradient(0, 0, 0, altura);
        gradientPurchases.addColorStop(0, 'rgba(216, 127, 168, 0.55)');
        gradientPurchases.addColorStop(1, 'rgba(216, 127, 168, 0.05)');

        const gradientExpenses = ctx.createLinearGradient(0, 0, 0, altura);
        gradientExpenses.addColorStop(0, 'rgba(240, 183, 117, 0.55)');
        gradientExpenses.addColorStop(1, 'rgba(240, 183, 117, 0.05)');

        const selected = this.state.selectedCategories || [];
        const datasets = [];
        if (selected.includes('sales')) {
            datasets.push({
                label: 'Ventas',
                data: sales,
                borderColor: '#4f7da8',
                backgroundColor: gradientSales,
                tension: 0.2,
                fill: true,
                pointRadius: 3,
            });
        }

        // Combinado: Compras + Gastos (una sola línea sumando ambas)
        if (selected.includes('purchases_expenses')) {
            const combined = purchases.map((val, i) => (val || 0) + (expenses[i] || 0));
            const combinedGradient = ctx.createLinearGradient(0, 0, 0, altura);
            combinedGradient.addColorStop(0, 'rgba(196, 120, 160, 0.55)');
            combinedGradient.addColorStop(1, 'rgba(196, 120, 160, 0.05)');
            datasets.push({
                label: 'Compras + Gastos',
                data: combined,
                borderColor: '#a05980',
                backgroundColor: combinedGradient,
                tension: 0.2,
                fill: true,
                pointRadius: 3,
            });
        } else {
            // Individuales (solo si NO está el combinado)
            if (selected.includes('purchases')) {
                datasets.push({
                    label: 'Compras',
                    data: purchases,
                    borderColor: '#c25f92',
                    backgroundColor: gradientPurchases,
                    tension: 0.2,
                    fill: true,
                    pointRadius: 3,
                });
            }
            if (selected.includes('expenses')) {
                datasets.push({
                    label: 'Gastos',
                    data: expenses,
                    borderColor: '#d98f3b',
                    backgroundColor: gradientExpenses,
                    tension: 0.2,
                    fill: true,
                    pointRadius: 3,
                });
            }
        }

        this.chartLine = new Chart(ctx, {
            type: 'line',
            data: {
                labels: labels,
                datasets: datasets,
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: true, position: 'top' },
                    title: {
                        display: true,
                        text: 'Evolución mensual',
                        font: { size: 16 }
                    }
                },
                scales: {
                    y: { beginAtZero: true }
                }
            }
        });
    }

    formatMonthLabel(label) {
        if (!label) return '';
        const meses = ['ene', 'feb', 'mar', 'abr', 'may', 'jun',
                       'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
        const partes = label.split('-');
        if (partes.length >= 2) {
            const mes = meses[parseInt(partes[1], 10) - 1] || partes[1];
            return `${mes} ${partes[0]}`;
        }
        return label;
    }
}

FinanceBalanceDashboard.template = "lacasanueva.FinanceBalanceDashboard";

registry.category("actions").add("lacasanueva.finance_balance", FinanceBalanceDashboard);
