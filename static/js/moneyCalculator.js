/* moneyCalculator.js
   Reusable USD→RWF calculator for booking forms (car & room).

   How it works:
   - Looks for either car or room booking form:
       #car-booking-form  (pickup/dropoff)
       #room-booking-form (check_in/check_out)
   - Reads unit USD price from: <form data-price-per-unit-usd="...">
   - FX rate:
       1) form.dataset.usdRwfRate
       2) window.PLUTO_USD_RWF_RATE
       3) 1400 (default)
   - Updates:
       #total-price           (USD, xx.xx)
       #total-price-rwf       (RWF, integer, formatted)
       #fx-rate               (RWF per USD, formatted)
       #pay_amount_usd        (hidden, xx.xx)
       #pay_amount_rwf        (hidden, integer)
*/

(function (w, d) {
    "use strict";

    function fmtInt(n) {
        return Math.round(n).toLocaleString();
    }
    function daysBetween(startEl, endEl) {
        if (!startEl || !endEl) return 0;
        const s = new Date(startEl.value);
        const e = new Date(endEl.value);
        const ms = e - s;
        if (!isFinite(ms) || ms <= 0) return 0;
        return ms / 86400000;
    }

    function findContext() {
        // Try car first, then room
        let form = d.getElementById("car-booking-form");
        let start = d.getElementById("id_pickup_date");
        let end = d.getElementById("id_dropoff_date");
        let kind = "car";
        if (!form || !start || !end) {
            form = d.getElementById("room-booking-form");
            start = d.getElementById("id_check_in");
            end = d.getElementById("id_check_out");
            kind = form ? "room" : "";
        }
        return { form, start, end, kind };
    }

    function init() {
        const { form, start, end } = findContext();
        if (!form || !start || !end) return;

        // sources for numbers
        const unitUsd = Number(form.dataset.pricePerUnitUsd || "0");
        let rate =
            Number(form.dataset.usdRwfRate || "0") ||
            Number(w.PLUTO_USD_RWF_RATE || "0") ||
            1400;

        // targets
        const usdEl = d.getElementById("total-price");
        const rwfEl = d.getElementById("total-price-rwf");
        const rateEl = d.getElementById("fx-rate");
        const hidUsd = d.getElementById("pay_amount_usd");
        const hidRwf = d.getElementById("pay_amount_rwf");

        function recalc() {
            const days = daysBetween(start, end);
            const usd = days * unitUsd;
            const rwf = Math.round(usd * rate);

            if (usdEl) usdEl.textContent = usd > 0 ? usd.toFixed(2) : "0.00";
            if (rwfEl) rwfEl.textContent = rwf > 0 ? fmtInt(rwf) : "0";
            if (rateEl) rateEl.textContent = fmtInt(rate);
            if (hidUsd) hidUsd.value = usd > 0 ? usd.toFixed(2) : "0";
            if (hidRwf) hidRwf.value = String(rwf > 0 ? rwf : 0);
        }

        ["change", "input"].forEach((ev) => {
            start.addEventListener(ev, recalc);
            end.addEventListener(ev, recalc);
        });

        // first paint
        recalc();

        // small API if you ever need to update rate dynamically
        w.MoneyCalc = {
            setRate(newRate) {
                const r = Number(newRate);
                if (!isNaN(r) && r > 0) {
                    rate = r;
                    if (rateEl) rateEl.textContent = fmtInt(rate);
                    recalc();
                }
            },
            recalc,
        };
    }

    if (d.readyState === "loading") {
        d.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }
})(window, document);
