"""'Professionals' tab: the care team's contacts.

Same layout as the aids tab: the saved contacts go first (they are what you
come here for), and the button to add a new one goes below them.
"""

import streamlit as st

from src.contacts import (
    ROLE_ICONS,
    ROLES,
    add_professional,
    delete_professional,
    list_professionals,
    phone_link,
    update_professional,
)


def render_contacts_tab() -> None:
    if "contact_message" in st.session_state:
        st.toast(st.session_state.pop("contact_message"))

    st.subheader("El teu equip de salut")
    professionals = list_professionals()
    if not professionals:
        st.caption(
            "Encara no hi ha cap contacte. Afegeix el teu neuròleg, fisio o infermera "
            "per tenir-los sempre a mà."
        )
    for professional in professionals:
        contact_card(professional)

    if st.button("➕ Afegeix un professional", type="primary", width="stretch"):
        add_dialog()


def contact_card(professional: dict) -> None:
    with st.container(border=True):
        col_info, col_button = st.columns([4, 1])
        with col_info:
            icon = ROLE_ICONS.get(professional["role"], "👤")
            st.markdown(f"{icon} **{professional['name']}** · {professional['role']}")
            if professional["place"]:
                st.caption(f"📍 {professional['place']}")
            # Links: on a phone, tapping them starts a call or a new email.
            links = []
            if professional["phone"]:
                links.append(f"📞 [{professional['phone']}]({phone_link(professional['phone'])})")
            if professional["email"]:
                links.append(f"✉️ [{professional['email']}](mailto:{professional['email']})")
            if links:
                st.markdown(" · ".join(links))
            if professional["notes"]:
                st.caption(f"📝 {professional['notes']}")
        with col_button:
            if st.button("✏️ Edita", key=f"edit_professional_{professional['id']}", width="stretch"):
                edit_dialog(professional)


def professional_fields(defaults: dict, key: str) -> dict:
    """The boxes of the add and edit windows. No st.form: inside a dialog each
    click only reruns the dialog, so the 'which specialty' box can appear
    only when 'Altre' is chosen."""
    saved_role = defaults.get("role", ROLES[0])
    is_custom = saved_role not in ROLES
    role = st.selectbox(
        "Què és?",
        ROLES,
        index=ROLES.index("Altre") if is_custom else ROLES.index(saved_role),
        key=f"role_{key}",
    )
    if role == "Altre":
        role = st.text_input(
            "Quina especialitat? (p. ex. Logopeda, Uròleg/oga)",
            value=saved_role if is_custom else "",
            key=f"custom_role_{key}",
        ).strip() or "Altre"
    name = st.text_input("Nom", value=defaults.get("name", ""), key=f"name_{key}")
    col_phone, col_email = st.columns(2)
    phone = col_phone.text_input("Telèfon", value=defaults.get("phone", ""), key=f"phone_{key}")
    email = col_email.text_input("Correu", value=defaults.get("email", ""), key=f"email_{key}")
    place = st.text_input(
        "Centre (opcional)", value=defaults.get("place", ""), key=f"place_{key}"
    )
    notes = st.text_area(
        "Notes (opcional, p. ex. horari de trucades)",
        value=defaults.get("notes", ""),
        key=f"notes_{key}",
        height=80,
    )
    return {
        "name": name,
        "role": role,
        "phone": phone,
        "email": email,
        "place": place,
        "notes": notes,
    }


def check_fields(fields: dict) -> str | None:
    """Returns what is wrong, or None if the contact can be saved."""
    if not fields["name"].strip():
        return "Escriu el nom."
    if fields["email"].strip() and "@" not in fields["email"]:
        return "El correu no sembla correcte."
    return None


@st.dialog("➕ Nou professional")
def add_dialog() -> None:
    fields = professional_fields({}, "new")
    if st.button("Desa el contacte", type="primary"):
        problem = check_fields(fields)
        if problem:
            st.warning(problem)
        else:
            add_professional(**fields)
            st.session_state["contact_message"] = "✅ Contacte desat"
            st.rerun()


@st.dialog("✏️ Edita el contacte")
def edit_dialog(professional: dict) -> None:
    key = f"edit_{professional['id']}"
    fields = professional_fields(professional, key)
    col_save, col_delete = st.columns(2)
    if col_save.button("Desa els canvis", type="primary", width="stretch"):
        problem = check_fields(fields)
        if problem:
            st.warning(problem)
        else:
            update_professional(professional["id"], **fields)
            st.session_state["contact_message"] = "✅ Contacte actualitzat"
            st.rerun()
    if col_delete.button("🗑️ Esborra el contacte", width="stretch"):
        delete_professional(professional["id"])
        st.session_state["contact_message"] = "Contacte esborrat"
        st.rerun()
