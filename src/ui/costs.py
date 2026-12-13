"""'Costos' and 'Ajuts' tabs, and the aid header shown above all tabs."""

from datetime import date

import streamlit as st

from src.costs import (
    AID_TYPES,
    DEFAULT_HOURLY_RATE,
    PERIODS,
    add_aid,
    add_category,
    add_expense,
    category_units,
    days_until,
    delete_aid,
    delete_expense,
    expenses_between,
    frequent_other_notes,
    list_aids,
    list_categories,
    list_expenses,
    waiting_aids,
    move_other_note_to_category,
    next_review,
    paid_while_waiting,
    paid_while_waiting_any,
    period_start,
    set_category_active,
    suggested_review_date,
    totals_by_category,
    update_aid,
    wait_level,
    waiting_days,
)
from src.weather import today_local

REVIEW_HELP = (
    "Si la deixes buida i l'ajut està resolt, la calculem amb la norma general: "
    "**Dependència**, 6 mesos després de la resolució (abans si empitjores clarament); "
    "**Discapacitat**, 2 anys (abans si hi ha canvis importants documentats); "
    "**Incapacitat permanent**, la data que indica la resolució. "
    "Si la teva resolució diu una altra data, posa aquella."
)


def nice_date(day_text: str) -> str:
    """'2026-12-12' -> '12/12/2026'."""
    return date.fromisoformat(day_text).strftime("%d/%m/%Y")


def show_coloured(level: str, text: str) -> None:
    """Green, orange or red box depending on how long the wait is."""
    if level == "ok":
        st.success(text)
    elif level == "late":
        st.warning(text)
    else:
        st.error(text)




def render_aid_header() -> None:
    """Left: every aid still waiting (longest first). Right: the next review date."""
    today = today_local()
    aids = list_aids()
    waiting = waiting_aids(aids, today)
    review = next_review(aids)
    if not waiting and review is None:
        return

    col_wait, col_review = st.columns(2)
    with col_wait:
        for aid in waiting:
            days = waiting_days(aid, today)
            show_coloured(
                wait_level(days),
                f"⏳ **{aid['name']}**: "
                + ("sol·licitat avui" if days == 0 else f"{days} dies esperant"),
            )
    with col_review:
        if review is not None:
            left = days_until(review["review_date"], today)
            if left > 0:
                st.info(
                    f"🔄 Revisió de **{review['name']}**: d'aquí a {left} dies "
                    f"({nice_date(review['review_date'])})"
                )
            else:
                st.info(f"🔄 Ja pots demanar la revisió de **{review['name']}**")




def render_costs_tab() -> None:
    today = today_local()
    categories = list_categories()
    units = category_units(categories)
    shown = [category["name"] for category in categories if category["active"]]
    expenses = list_expenses()

    if "saved_message" in st.session_state:
        st.toast(st.session_state.pop("saved_message"))

    summary(expenses, units, today)
    suggestions(expenses, [category["name"] for category in categories])

    # Example data is loaded from the sidebar ("Mode jurat / demo"), not here.
    row_1 = st.columns(2)
    if row_1[0].button("➕ Afegeix una despesa", type="primary", width="stretch"):
        expense_form(today, shown, units)
    if row_1[1].button(f"📋 Despeses apuntades ({len(expenses)})", width="stretch"):
        expense_list(expenses, units)
    if st.button("⚙️ Gestiona les categories", width="stretch"):
        manage_categories()


def render_aids_tab() -> None:
    today = today_local()
    units = category_units(list_categories())
    aid_list(list_aids(), list_expenses(), units, today)
    if st.button("➕ Nova sol·licitud d'ajut", type="primary", width="stretch"):
        aid_form(today)


def category_label(name: str, unit: str) -> str:
    """Name with its unit, only once: 'Cura informal (hores)', but 'Altres (€)' stays as it is."""
    unit_text = "hores" if unit == "h" else "€"
    if unit_text in name:
        return name
    return f"{name} ({unit_text})"


@st.dialog("➕ Afegeix una despesa")
def expense_form(today: date, shown: list[str], units: dict) -> None:
    with st.form("new_expense", clear_on_submit=True):
        day = st.date_input("Data", value=today, format="DD/MM/YYYY")
        category = st.selectbox(
            "Categoria", shown, format_func=lambda name: category_label(name, units[name])
        )
        amount = st.number_input(
            "Quantitat (€ o hores, segons la categoria)", min_value=0.0, step=1.0
        )
        note = st.text_input("Nota (opcional)")
        if st.form_submit_button("Desa la despesa", type="primary"):
            if amount > 0:
                add_expense(day, category, amount, note)
                st.session_state["saved_message"] = "✅ Despesa desada"
                st.rerun()
            else:
                st.warning("La quantitat ha de ser més gran que 0.")


@st.dialog("➕ Nova sol·licitud d'ajut")
def aid_form(today: date) -> None:
    """Only what you know when you apply. The resolution is added later,
    with the 'Resol' button next to each application."""
    aid_type = st.selectbox("Tipus d'ajut", AID_TYPES)
    other_name = ""
    if aid_type == "Altre":
        other_name = st.text_input("Nom de l'ajut")
    applied = st.date_input("Data de sol·licitud", value=today, format="DD/MM/YYYY")
    if st.button("Desa la sol·licitud", type="primary"):
        name = other_name.strip() if aid_type == "Altre" else aid_type
        if name:
            add_aid(name, applied)
            st.rerun()
        else:
            st.warning("Escriu el nom de l'ajut.")


def suggestions(expenses: list[dict], all_names: list[str]) -> None:
    """If the same note keeps appearing in 'Altres', offer to make it a category."""
    for item in frequent_other_notes(expenses, all_names):
        col_text, col_button = st.columns([3, 1])
        with col_text:
            st.info(
                f"💡 Has apuntat **{item['note']}** {item['count']} cops a Altres. "
                "Vols que sigui una categoria pròpia?"
            )
        with col_button:
            if st.button("Crea-la", key=f"suggest_{item['note']}"):
                add_category(item["note"], item["unit"])
                move_other_note_to_category(item["note"], item["note"])
                st.rerun()


def bars(totals: dict, unit: str) -> None:
    """One bar per category, longest first. The biggest category fills the bar."""
    if not totals:
        st.caption("Res apuntat en aquest període.")
        return
    biggest = max(totals.values())
    for name, amount in sorted(totals.items(), key=lambda item: item[1], reverse=True):
        st.progress(amount / biggest, text=f"{name}: {amount:.0f} {unit}")


def summary(expenses: list[dict], units: dict, today: date) -> None:
    st.subheader("📊 Resum")
    period = st.radio("Període", PERIODS, index=len(PERIODS) - 1, horizontal=True)
    selected = expenses_between(expenses, period_start(period, today), today)
    money, hours = totals_by_category(selected, units)

    col_money, col_time = st.columns(2)
    with col_money:
        st.metric("💶 Diners", f"{sum(money.values()):.0f} €")
        bars(money, "€")
    with col_time:
        total_hours = sum(hours.values())
        st.metric("⏱️ Temps", f"{total_hours:.0f} h")
        bars(hours, "h")
        rate = st.number_input(
            "Valor d'una hora de cura (€/h)",
            min_value=0.0,
            value=DEFAULT_HOURLY_RATE,
            step=1.0,
            help="Estimació. Per defecte, 11,43 €/h: mitjana de 91 estudis de cost de "
            "malalties (valors de 2015, Oliva-Moreno et al. 2017).",
        )
        st.caption(f"≈ **{total_hours * rate:.0f} €** si s'haguessin de pagar")


def aid_list(aids: list[dict], expenses: list[dict], units: dict, today: date) -> None:
    st.subheader("Sol·licituds d'ajut")
    if not aids:
        st.caption("Encara no hi ha cap sol·licitud.")
    else:
        # One number for all the waits: an expense inside two waits counts once.
        total = paid_while_waiting_any(expenses, aids, today, units)
        st.metric(
            "💸 Total pagat de la teva butxaca mentre esperaves algun ajut",
            f"{total:.0f} €",
            help="Cada despesa compta una sola vegada, encara que caigui dins de "
            "l'espera de diverses sol·licituds alhora. A cada sol·licitud de sota "
            "hi ha el que vas pagar durant la seva espera.",
        )
    for aid in aids:
        with st.container(border=True):
            col_info, col_button = st.columns([4, 1])
            with col_info:
                days = waiting_days(aid, today)
                paid = paid_while_waiting(expenses, aid, today, units)
                status = "resolt" if aid["resolved_date"] else "en espera"
                show_coloured(
                    wait_level(days), f"**{aid['name']}** ({status}): **{days} dies**"
                )
                st.write(f"Pagat de la teva butxaca mentre esperes: **{paid:.0f} €**")
                if aid["resolved_date"] and aid["amount_granted"]:
                    st.write(f"Concedit: **{aid['amount_granted']:.0f} €/mes**")
                if aid["review_date"]:
                    st.caption(
                        f"🔄 Revisió possible a partir del {nice_date(aid['review_date'])}"
                    )
            with col_button:
                label = "✏️ Edita" if aid["resolved_date"] else "✅ Resol"
                if st.button(label, key=f"resolve_{aid['id']}", width="stretch"):
                    resolve_aid(aid, today)


@st.dialog("📄 Resolució de l'ajut")
def resolve_aid(aid: dict, today: date) -> None:
    """Close an application: when it was resolved, how much was granted and when
    you can ask for a review. Also lets you delete the application."""
    st.write(f"**{aid['name']}** · sol·licitat el {nice_date(aid['applied_date'])}")
    with st.form(f"resolve_aid_{aid['id']}"):
        resolved = st.date_input(
            "Data de resolució",
            value=date.fromisoformat(aid["resolved_date"]) if aid["resolved_date"] else today,
            format="DD/MM/YYYY",
        )
        amount_granted = st.number_input(
            "Import mensual concedit (€, 0 si te l'han denegat)",
            min_value=0.0,
            value=float(aid["amount_granted"] or 0.0),
            step=10.0,
        )
        review = st.date_input(
            "Pots demanar revisió a partir del…",
            value=date.fromisoformat(aid["review_date"]) if aid["review_date"] else None,
            format="DD/MM/YYYY",
            help=REVIEW_HELP,
        )
        if st.form_submit_button("Desa la resolució", type="primary"):
            if review is None:
                review = suggested_review_date(aid["name"], resolved)
            update_aid(aid["id"], resolved, review, amount_granted)
            st.rerun()

    col_reopen, col_delete = st.columns(2)
    if aid["resolved_date"] and col_reopen.button("↩️ Torna a «en espera»"):
        update_aid(aid["id"], None, None, 0.0)
        st.rerun()
    if col_delete.button("🗑️ Esborra la sol·licitud"):
        delete_aid(aid["id"])
        st.rerun()


@st.dialog("📋 Despeses apuntades", width="large")
def expense_list(expenses: list[dict], units: dict) -> None:
    """Latest expenses, newest first, each with a delete button."""
    if not expenses:
        st.caption("Encara no hi ha cap despesa.")
    for expense in list(reversed(expenses))[:30]:
        unit = "h" if units.get(expense["category"]) == "h" else "€"
        col_text, col_button = st.columns([5, 1], vertical_alignment="center")
        with col_text:
            note = f" · {expense['note']}" if expense["note"] else ""
            st.write(
                f"{nice_date(expense['date'])} · {expense['category']} · "
                f"**{expense['amount']:.0f} {unit}**{note}"
            )
        with col_button:
            if st.button("🗑️", key=f"delete_expense_{expense['id']}"):
                delete_expense(expense["id"])
                st.rerun()
    if len(expenses) > 30:
        st.caption("Només es mostren les 30 més recents.")


@st.dialog("⚙️ Gestiona les categories")
def manage_categories() -> None:
    """Create your own categories and hide the ones you don't use."""
    categories = list_categories()
    with st.form("new_category", clear_on_submit=True):
        name = st.text_input("Nova categoria (p. ex. Psicologia, Taxi)")
        unit = st.radio(
            "Es compta en…",
            ["€", "h"],
            format_func=lambda u: "Diners (€)" if u == "€" else "Temps (hores)",
            horizontal=True,
        )
        if st.form_submit_button("Crea la categoria", type="primary"):
            if name.strip():
                add_category(name.strip(), unit)
                st.rerun()
            else:
                st.warning("Escriu un nom.")

    st.write("**Categories que es mostren** (amagar-ne una no esborra les despeses):")
    for category in categories:
        shown = st.checkbox(
            category_label(category["name"], category["unit"]),
            value=bool(category["active"]),
            key=f"show_{category['name']}",
        )
        if shown != bool(category["active"]):
            set_category_active(category["name"], shown)
