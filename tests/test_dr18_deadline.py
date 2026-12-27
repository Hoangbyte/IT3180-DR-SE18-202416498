import re
import pytest
from app.extensions import db
from app.models import Assessment, AssessmentQuestion, Subject
from test_sprint3_features import _create_user, _create_question_with_options, _login


@pytest.mark.parametrize("minutes", [20, 40, 10])
def test_dr18_fixed_deadline(client, monkeypatch, minutes):
    from app.library import routes
    student = _create_user("student18@example.test", "student")
    teacher = _create_user("teacher18@example.test", "teacher")
    subject = Subject(code="DR18", name="Demo", is_active=True)
    db.session.add(subject)
    db.session.flush()
    q, _, _ = _create_question_with_options(subject.id, 5.0, "T", "Demo")
    exam = Assessment(subject_id=subject.id, title="Fixed quiz", type="quiz",
                      duration_minutes=20, pass_score=50, is_active=True)
    db.session.add(exam)
    db.session.flush()
    db.session.add(AssessmentQuestion(assessment_id=exam.id, question_id=q.id,
                                      order_num=1, points=1.0))
    db.session.commit()
    staff = client.application.test_client()
    assert _login(client, student.email).status_code == 200
    assert _login(staff, teacher.email).status_code == 200
    now = routes.utcnow()
    monkeypatch.setattr(routes, "utcnow", lambda: now)

    def reload_quiz():
        page = client.get(f"/quiz?id={exam.id}")
        assert page.status_code == 200
        seconds = int(re.search(r"remainingSeconds:\s*(\d+)", page.get_data(as_text=True))[1])
        rows = client.get("/api/attempts").get_json()["data"]
        assert len(rows) == 1 and rows[0]["status"] == "in_progress"
        return rows[0]["id"], seconds

    before = reload_quiz()
    change = staff.put(f"/api/admin/assessments/{exam.id}", json={"duration_minutes": minutes})
    assert change.status_code in (200, 409), change.get_json()
    after = reload_quiz()
    print(f"20 -> {minutes} min, HTTP {change.status_code}, (attempt_id, seconds): {before} -> {after}")
    assert before[1] == 1200
    assert after == before
    if minutes == 20:
        assert change.status_code == 200
    assert client.post(f"/api/attempts/{before[0]}/submit", json={"answers": {}}).status_code == 200
    retry = staff.put(f"/api/admin/assessments/{exam.id}", json={"duration_minutes": minutes})
    assert retry.status_code == 200
    db.session.refresh(exam)
    assert exam.duration_minutes == minutes
