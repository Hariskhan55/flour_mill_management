/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatFloat } from "@web/core/utils/numbers";

export class FmsDashboard extends Component {
    static template = "fms_dashboard.Dashboard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ data: null, loading: true });
        onWillStart(() => this.load());
    }

    async load() {
        this.state.loading = true;
        this.state.data = await this.orm.call("fms.dashboard", "get_dashboard_data", []);
        this.state.loading = false;
    }

    kg(value) {
        return `${formatFloat(value || 0, { digits: [false, 0] })} kg`;
    }

    pct(value) {
        return `${formatFloat(value || 0, { digits: [false, 1] })} %`;
    }

    money(value) {
        const currency = this.state.data.currency;
        const amount = formatFloat(value || 0, { digits: [false, 0] });
        return currency.position === "before" ? `${currency.symbol} ${amount}` : `${amount} ${currency.symbol}`;
    }

    hours(value) {
        return `${formatFloat(value || 0, { digits: [false, 1] })} h`;
    }

    barWidth(value, rows, key) {
        const max = Math.max(...rows.map((row) => row[key] || 0), 1);
        return `width: ${Math.max(((value || 0) / max) * 100, 1)}%`;
    }

    alertIcon(level) {
        return {
            critical: "fa-exclamation-circle",
            warning: "fa-exclamation-triangle",
            info: "fa-info-circle",
        }[level];
    }

    alertLabel(level) {
        return { critical: "Critical", warning: "Warning", info: "Note" }[level];
    }

    open(xmlid) {
        this.action.doAction(xmlid);
    }
}

registry.category("actions").add("fms_dashboard", FmsDashboard);
