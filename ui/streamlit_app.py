"""Streamlit front end. Talks only to the FastAPI service."""
import os

import requests
import streamlit as st

API = os.environ.get("API_URL", "http://localhost:8000")

st.set_page_config(page_title="Knowledge Assistant", page_icon="📚")


def call(method, path, **kwargs):
    headers = {}
    if token := st.session_state.get("token"):
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = requests.request(method, API + path, headers=headers,
                                    timeout=180, **kwargs)
    except requests.RequestException:
        st.error(f"Cannot reach the API at {API}")
        st.stop()
    if response.status_code == 401 and token:
        st.session_state.clear()
        st.rerun()
    if not response.ok:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        st.error(str(detail))
        return None
    return response.json() if response.content else {}


def login_page():
    st.title("📚 Knowledge Assistant")
    with st.form("login"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        if st.form_submit_button("Sign in"):
            data = call("POST", "/auth/login",
                        data={"username": username, "password": password})
            if data:
                st.session_state.token = data["access_token"]
                st.rerun()


def show_sources(sources):
    for s in sources:
        page = f", page {s['page']}" if s["page"] else ""
        with st.expander(f"[{s['ref']}] {s['filename']}{page} (similarity {s['score']})"):
            st.text(s["snippet"])


def chat():
    history = st.session_state.setdefault("history", [])
    for message in history:
        with st.chat_message(message["role"]):
            st.markdown(message["text"])
            show_sources(message.get("sources", []))
    if question := st.chat_input("Ask about company documents"):
        with st.chat_message("user"):
            st.markdown(question)
        with st.spinner("Searching documents..."):
            result = call("POST", "/ask", json={"question": question})
        if result:
            history.append({"role": "user", "text": question})
            history.append({"role": "assistant", "text": result["answer"],
                            "sources": result["sources"]})
            st.rerun()


def documents(is_admin):
    docs = call("GET", "/documents") or []
    st.subheader("Documents you can access")
    st.dataframe(
        [{"id": d["id"], "file": d["filename"],
          "departments": ", ".join(d["departments"])} for d in docs],
        hide_index=True,
    )
    if not is_admin:
        return
    st.subheader("Upload")
    with st.form("upload", clear_on_submit=True):
        file = st.file_uploader("PDF, DOCX or TXT", type=["pdf", "docx", "txt"])
        departments = st.text_input("Departments (comma separated)", "general")
        allowed = st.text_input("Extra users allowed (optional)")
        if st.form_submit_button("Index document") and file:
            result = call("POST", "/documents",
                          files={"file": (file.name, file.getvalue())},
                          data={"departments": departments, "allowed_users": allowed})
            if result:
                st.success(f"Indexed {result['filename']} ({result['chunks']} chunks)")
    if docs:
        st.subheader("Delete")
        chosen = st.selectbox("Document", docs,
                              format_func=lambda d: f"{d['id']}: {d['filename']}")
        if st.button("Delete document"):
            if call("DELETE", f"/documents/{chosen['id']}") is not None:
                st.rerun()


def users_admin():
    with st.form("new_user", clear_on_submit=True):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        role = st.selectbox("Role", ["employee", "admin"])
        departments = st.text_input("Departments (comma separated)")
        if st.form_submit_button("Create user"):
            body = {"username": username, "password": password, "role": role,
                    "departments": [d for d in departments.split(",") if d.strip()]}
            if call("POST", "/users", json=body):
                st.success(f"Created {username}")


def main():
    if "token" not in st.session_state:
        login_page()
        return
    me = call("GET", "/me")
    if not me:
        return
    is_admin = me["role"] == "admin"
    with st.sidebar:
        st.write(f"**{me['username']}** ({me['role']})")
        st.caption("Departments: " + (", ".join(me["departments"]) or "none"))
        pages = ["Chat", "Documents"] + (["Users"] if is_admin else [])
        page = st.radio("Page", pages)
        if st.button("Sign out"):
            st.session_state.clear()
            st.rerun()
    if page == "Chat":
        chat()
    elif page == "Documents":
        documents(is_admin)
    else:
        users_admin()


main()
