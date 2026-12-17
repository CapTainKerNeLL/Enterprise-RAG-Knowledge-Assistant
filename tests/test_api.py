SALARY = b"The finance salary band for analysts is 14 to 18 lakh per year."


def upload(client, auth, data=SALARY, departments="finance", name="bands.txt", **extra):
    return client.post("/documents", headers=auth("admin"),
                       files={"file": (name, data)},
                       data={"departments": departments, **extra})


def ask(client, auth, user, question="What is the salary band for finance analysts?"):
    return client.post("/ask", headers=auth(user), json={"question": question}).json()


def test_login_rejects_wrong_password(client):
    response = client.post("/auth/login", data={"username": "admin", "password": "nope-nope"})
    assert response.status_code == 401


def test_endpoints_require_token(client):
    assert client.get("/documents").status_code == 401
    assert client.post("/ask", json={"question": "hello there"}).status_code == 401


def test_only_admin_can_upload_delete_and_add_users(client, auth):
    headers = auth("hari")
    assert client.post("/documents", headers=headers, files={"file": ("a.txt", b"x")},
                       data={"departments": "hr"}).status_code == 403
    assert client.delete("/documents/1", headers=headers).status_code == 403
    body = {"username": "eve", "password": "password123", "role": "admin"}
    assert client.post("/users", headers=headers, json=body).status_code == 403


def test_answer_has_citation(client, auth):
    assert upload(client, auth).status_code == 201
    result = ask(client, auth, "fiona")
    assert result["answered"]
    assert result["sources"][0]["filename"] == "bands.txt"


def test_other_department_sees_nothing(client, auth):
    upload(client, auth)
    result = ask(client, auth, "hari")
    assert not result["answered"] and result["sources"] == []
    assert "lakh" not in result["answer"]
    assert client.get("/documents", headers=auth("hari")).json() == []


def test_per_user_grant(client, auth):
    upload(client, auth, allowed_users="hari")
    assert ask(client, auth, "hari")["answered"]


def test_general_documents_visible_to_all(client, auth):
    upload(client, auth, departments="general")
    assert ask(client, auth, "hari")["answered"]


def test_irrelevant_question_is_refused(client, auth):
    upload(client, auth, departments="general")
    assert not ask(client, auth, "hari", "Recommend a pizza topping")["answered"]


def test_uncited_answer_is_refused(client, auth, monkeypatch):
    from app.providers import Answer

    upload(client, auth)
    monkeypatch.setattr(
        client.app.state.service.provider, "answer",
        lambda q, p: Answer(answerable=True, answer="made up", cited_sources=[99]))
    assert not ask(client, auth, "fiona")["answered"]


def test_duplicate_and_bad_type_rejected(client, auth):
    assert upload(client, auth).status_code == 201
    assert upload(client, auth).status_code == 409
    assert upload(client, auth, data=b"abc", name="x.exe").status_code == 422
    assert upload(client, auth, data=b"   ", name="empty.txt").status_code == 422
    assert upload(client, auth, data=b"broken", name="bad.pdf").status_code == 422


def test_delete_removes_from_search(client, auth):
    doc_id = upload(client, auth).json()["id"]
    assert client.delete(f"/documents/{doc_id}", headers=auth("admin")).status_code == 204
    assert not ask(client, auth, "fiona")["answered"]
