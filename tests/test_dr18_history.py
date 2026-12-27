import json
import pytest
from test_sprint3_features import _create_user, _login, _create_question_with_options
from app.extensions import db
from app.models import Subject, Assessment, Attempt

@pytest.mark.parametrize("retake", [False, True], ids=["resume", "retake"])
def test_dr18_history(client, retake):
    student = _create_user("history18@example.test", "student")
    subject = Subject(code="DR18", name="Math", is_active=True)
    db.session.add(subject)
    db.session.flush()
    options = {}
    for level in (5, 7, 8):
        q, right, wrong = _create_question_with_options(subject.id, level, "T", str(level))
        options[q.id] = right.id
    db.session.commit()
    assert _login(client, student.email).status_code == 200
    res = client.post("/api/practice/start", json={"subject_id": subject.id, "target_count": 5})
    assert res.status_code == 201
    data = res.get_json()["data"]
    aid, qid = data["attempt_id"], data["question"]["id"]
    answer = client.post(f"/api/practice/{aid}/answer", json={
        "question_id": qid, "selected_option_id": options[qid]})
    assert answer.status_code == 200
    if retake:
        assert client.post(f"/api/practice/{aid}/finish").status_code == 200
    row = next(x for x in client.get("/api/attempts").get_json()["data"] if x["id"] == aid)
    assert row["status"] == ("completed" if retake else "in_progress")
    assessment = db.session.get(Assessment, row["assessment_id"])
    assert assessment.description == "__ADAPTIVE_ENGINE__"
    assert not assessment.is_active and assessment.subject.is_active
    url = row.get("retake_url", row["quiz_url"] + "&retake=1") if retake else row["quiz_url"]
    response = client.get(url, follow_redirects=True)
    print(row["status"], url, response.status_code, response.get_json(silent=True))
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert f'initialSubjectId: "{subject.id}"' in page
    assert db.session.query(Attempt).count() == 1
    if retake:
        assert "resume: null" in page
        new = client.post("/api/practice/start", json={"subject_id": subject.id, "target_count": 5})
        assert new.status_code == 201 and new.get_json()["data"]["attempt_id"] != aid
        assert db.session.get(Attempt, aid).status == "completed"
    else:
        state = json.JSONDecoder().raw_decode(page.split("resume: ", 1)[1])[0]
        assert state["attempt_id"] == aid and state["target_count"] == 5
        assert state["question_number"] == 2 and state["correct_answers"] == 1
        next_id = state["question"]["id"]
        assert next_id == answer.get_json()["data"]["next_question"]["id"]
        result = client.post(f"/api/practice/{aid}/answer", json={
            "question_id": next_id, "selected_option_id": options[next_id]})
        assert result.get_json()["data"]["correct_answers"] == 2
