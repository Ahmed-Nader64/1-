"""Tests for Phase 9: Short/Medium/Long-Term Goals, Milestones, and Evidence-Based Skills."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from app.extensions import db
from app.models.focus_session import FocusSession
from app.models.goal import Goal, GoalMilestone
from app.models.habit import Habit, HabitLog
from app.models.knowledge import LearningRecord
from app.models.skill import Skill, SkillAssessment
from app.models.task import DailyTask
from app.models.user import User
from app.services.habit_service import create_habit
from app.services.identity_service import create_identity
from tests.conftest import extract_csrf_token


def _register_and_login(
    client,
    *,
    email: str,
    display_name: str = "Goal Builder",
    timezone_name: str = "UTC",
) -> User:
    user = User(
        email=email,
        display_name=display_name,
        timezone=timezone_name,
        onboarding_completed=True,
    )
    user.set_password("StrongPassword123!")
    db.session.add(user)
    db.session.commit()

    csrf = extract_csrf_token(client.get("/login").get_data(as_text=True))
    resp = client.post(
        "/login",
        data={
            "csrf_token": csrf,
            "email": email,
            "password": "StrongPassword123!",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 302
    return user


def _logout(client) -> None:
    page = client.get("/focus")
    csrf = extract_csrf_token(page.get_data(as_text=True))
    client.post("/logout", data={"csrf_token": csrf})


def _get_csrf(client, path: str = "/goals/") -> str:
    resp = client.get(path)
    assert resp.status_code == 200
    return extract_csrf_token(resp.get_data(as_text=True))


def test_goals_and_skills_auth_guards(client):
    for path in ("/goals/", "/goals/new", "/goals/skills", "/goals/1", "/goals/skills/1"):
        resp = client.get(path)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]

    # Unauthenticated POST without CSRF is rejected by CSRFProtect with 400
    assert client.post("/goals/new", data={"title": "Blocked"}).status_code == 400

    # Unauthenticated POST with CSRF token redirects to /login
    csrf = extract_csrf_token(client.get("/login").get_data(as_text=True))
    for post_path in ("/goals/new", "/goals/skills", "/goals/1/milestones", "/goals/1/delete"):
        resp = client.post(post_path, data={"csrf_token": csrf, "title": "Blocked"})
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]


def test_create_goals_across_horizons_with_milestones_and_filters(client, app):
    with app.app_context():
        user = _register_and_login(client, email="goals-horizons@example.com")
        identity = create_identity(
            user.id,
            name="I am a full-stack engineer",
            category="learning",
            why_it_matters="Build reliable software that solves real problems",
        )
        today = date.today()

        # 1. Create Short-Term Goal
        csrf = _get_csrf(client, "/goals/new")
        short_resp = client.post(
            "/goals/new",
            data={
                "csrf_token": csrf,
                "title": "Ship portfolio landing page",
                "horizon": "short_term",
                "category": "craft_work",
                "priority": "high",
                "status": "active",
                "identity_id": str(identity.id),
                "start_date": today.isoformat(),
                "target_date": (today + timedelta(days=30)).isoformat(),
                "description": "Design, code, and deploy a clean personal portfolio.",
                "why_it_matters": "Make my recent engineering projects visible to peers.",
                "measurable_outcomes": "Deploy responsive static site\nPass accessibility audit",
                "initial_milestones": "Draft layout wireframe\nDeploy to production",
            },
            follow_redirects=True,
        )
        assert short_resp.status_code == 200
        assert b"Ship portfolio landing page" in short_resp.data

        # 2. Create Medium-Term Goal (5-step Web Development example)
        csrf = _get_csrf(client, "/goals/new")
        web_dev_milestones = (
            "Complete HTML and CSS\n"
            "Learn JavaScript\n"
            "Learn Flask\n"
            "Build a complete application\n"
            "Deploy a project"
        )
        med_resp = client.post(
            "/goals/new",
            data={
                "csrf_token": csrf,
                "title": "Become proficient in web development",
                "horizon": "medium_term",
                "category": "learning",
                "priority": "high",
                "status": "active",
                "identity_id": str(identity.id),
                "start_date": today.isoformat(),
                "target_date": (today + timedelta(days=180)).isoformat(),
                "description": "Master frontend fundamentals, Flask backend, and deployment.",
                "why_it_matters": "Transition into building production full-stack applications.",
                "measurable_outcomes": (
                    "Deploy 1 full-stack Flask web app with auth and tests\n"
                    "Write clean Alembic migrations"
                ),
                "initial_milestones": web_dev_milestones,
            },
            follow_redirects=True,
        )
        assert med_resp.status_code == 200
        med_html = med_resp.get_data(as_text=True)
        assert "Become proficient in web development" in med_html
        assert "Transition into building production full-stack applications." in med_html
        assert "I am a full-stack engineer" in med_html
        assert "Complete HTML and CSS" in med_html
        assert "Deploy a project" in med_html

        # 3. Create Long-Term Goal
        csrf = _get_csrf(client, "/goals/new")
        long_resp = client.post(
            "/goals/new",
            data={
                "csrf_token": csrf,
                "title": "Lead systems architecture across teams",
                "horizon": "long_term",
                "category": "craft_work",
                "priority": "medium",
                "status": "paused",
                "identity_id": str(identity.id),
                "start_date": today.isoformat(),
                "target_date": (today + timedelta(days=540)).isoformat(),
                "description": "Grow into principal-level technical design and mentorship.",
                "why_it_matters": "Multiply team effectiveness through durable architecture.",
                "measurable_outcomes": "Author 5 RFCs\nMentor 3 engineers",
                "initial_milestones": "",
            },
            follow_redirects=True,
        )
        assert long_resp.status_code == 200
        assert b"Lead systems architecture across teams" in long_resp.data

        # Verify persisted fields and ordered milestones in DB
        med_goal = db.session.scalar(
            select(Goal).where(
                Goal.user_id == user.id,
                Goal.title == "Become proficient in web development",
            )
        )
        assert med_goal is not None
        assert med_goal.horizon == "medium_term"
        assert med_goal.category == "learning"
        assert med_goal.priority == "high"
        assert med_goal.status == "active"
        assert med_goal.identity_id == identity.id
        assert med_goal.start_date == today
        assert med_goal.target_date == today + timedelta(days=180)
        assert med_goal.why_it_matters == "Transition into building production full-stack applications."
        assert len(med_goal.outcome_list) == 2
        assert [m.title for m in med_goal.milestones] == [
            "Complete HTML and CSS",
            "Learn JavaScript",
            "Learn Flask",
            "Build a complete application",
            "Deploy a project",
        ]
        assert [m.sort_order for m in med_goal.milestones] == [1, 2, 3, 4, 5]
        assert med_goal.milestone_stats == {"total": 5, "completed": 0, "progress_pct": 0}

        # Verify invalid target_date < start_date returns 400
        csrf = _get_csrf(client, "/goals/new")
        bad_dates = client.post(
            "/goals/new",
            data={
                "csrf_token": csrf,
                "title": "Invalid date range goal",
                "horizon": "short_term",
                "category": "learning",
                "priority": "low",
                "status": "active",
                "identity_id": "0",
                "start_date": today.isoformat(),
                "target_date": (today - timedelta(days=1)).isoformat(),
            },
        )
        assert bad_dates.status_code == 400

        # Verify list view & horizon filters
        all_resp = client.get("/goals/")
        assert all_resp.status_code == 200
        all_html = all_resp.get_data(as_text=True)
        assert "Ship portfolio landing page" in all_html
        assert "Become proficient in web development" in all_html
        assert "Lead systems architecture across teams" in all_html

        short_filter = client.get("/goals/?horizon=short_term").get_data(as_text=True)
        assert "Ship portfolio landing page" in short_filter
        assert "Become proficient in web development" not in short_filter

        med_filter = client.get("/goals/?horizon=medium_term").get_data(as_text=True)
        assert "Become proficient in web development" in med_filter
        assert "Lead systems architecture across teams" not in med_filter

        long_filter = client.get("/goals/?horizon=long_term").get_data(as_text=True)
        assert "Lead systems architecture across teams" in long_filter
        assert "Ship portfolio landing page" not in long_filter

        # Verify edit & status transition
        edit_csrf = _get_csrf(client, f"/goals/{med_goal.id}/edit")
        edit_resp = client.post(
            f"/goals/{med_goal.id}/edit",
            data={
                "csrf_token": edit_csrf,
                "title": "Become proficient in web development",
                "horizon": "medium_term",
                "category": "learning",
                "priority": "high",
                "status": "active",
                "identity_id": str(identity.id),
                "start_date": today.isoformat(),
                "target_date": (today + timedelta(days=200)).isoformat(),
                "description": "Updated scope with automated testing.",
                "why_it_matters": med_goal.why_it_matters,
                "measurable_outcomes": med_goal.measurable_outcomes,
            },
            follow_redirects=True,
        )
        assert edit_resp.status_code == 200
        assert b"Updated scope with automated testing." in edit_resp.data

        status_csrf = _get_csrf(client, f"/goals/{med_goal.id}")
        status_resp = client.post(
            f"/goals/{med_goal.id}/status",
            data={"csrf_token": status_csrf, "status": "completed"},
            follow_redirects=True,
        )
        assert status_resp.status_code == 200
        db.session.expire_all()
        refreshed = db.session.get(Goal, med_goal.id)
        assert refreshed.status == "completed"
        assert refreshed.completed_at is not None


def test_milestone_lifecycle_progress_evidence_reorder_and_delete(client, app):
    with app.app_context():
        user = _register_and_login(client, email="milestones@example.com")
        csrf = _get_csrf(client, "/goals/new")
        client.post(
            "/goals/new",
            data={
                "csrf_token": csrf,
                "title": "Become proficient in web development",
                "horizon": "medium_term",
                "category": "learning",
                "priority": "high",
                "status": "active",
                "identity_id": "0",
                "initial_milestones": (
                    "Complete HTML and CSS\n"
                    "Learn JavaScript\n"
                    "Learn Flask\n"
                    "Build a complete application\n"
                    "Deploy a project"
                ),
            },
            follow_redirects=True,
        )

        goal = db.session.scalar(select(Goal).where(Goal.user_id == user.id))
        assert goal is not None
        assert goal.milestone_stats == {"total": 5, "completed": 0, "progress_pct": 0}

        detail_html = client.get(f"/goals/{goal.id}").get_data(as_text=True)
        assert "0%" in detail_html

        m1, m2, m3, m4, m5 = goal.milestones

        # 1. Complete milestone 1 with evidence_note -> 20%
        csrf = _get_csrf(client, f"/goals/{goal.id}")
        t1_resp = client.post(
            f"/goals/{goal.id}/milestones/{m1.id}/toggle",
            data={
                "csrf_token": csrf,
                "evidence_note": "Built semantic HTML5 and responsive Bootstrap layout",
            },
            follow_redirects=True,
        )
        assert t1_resp.status_code == 200
        db.session.expire_all()
        goal = db.session.get(Goal, goal.id)
        assert goal.milestone_stats == {"total": 5, "completed": 1, "progress_pct": 20}
        assert db.session.get(GoalMilestone, m1.id).evidence_note == (
            "Built semantic HTML5 and responsive Bootstrap layout"
        )
        t1_html = t1_resp.get_data(as_text=True)
        assert "20%" in t1_html
        assert "Built semantic HTML5 and responsive Bootstrap layout" in t1_html

        # 2. Complete milestone 2 with evidence_note -> 40%
        csrf = _get_csrf(client, f"/goals/{goal.id}")
        t2_resp = client.post(
            f"/goals/{goal.id}/milestones/{m2.id}/toggle",
            data={
                "csrf_token": csrf,
                "evidence_note": "Built interactive DOM timer without external libraries",
            },
            follow_redirects=True,
        )
        assert t2_resp.status_code == 200
        db.session.expire_all()
        goal = db.session.get(Goal, goal.id)
        assert goal.milestone_stats == {"total": 5, "completed": 2, "progress_pct": 40}
        t2_html = t2_resp.get_data(as_text=True)
        assert "40%" in t2_html
        assert "Built interactive DOM timer without external libraries" in t2_html

        # 3. Add a 6th milestone
        csrf = _get_csrf(client, f"/goals/{goal.id}")
        add_resp = client.post(
            f"/goals/{goal.id}/milestones",
            data={
                "csrf_token": csrf,
                "title": "Write automated integration tests",
                "description": "Cover auth guards, CRUD, and isolation",
                "target_date": (date.today() + timedelta(days=90)).isoformat(),
            },
            follow_redirects=True,
        )
        assert add_resp.status_code == 200
        db.session.expire_all()
        goal = db.session.get(Goal, goal.id)
        assert len(goal.milestones) == 6
        m6 = goal.milestones[-1]
        assert m6.title == "Write automated integration tests"
        assert m6.sort_order == 6

        # 4. Reorder up and down
        csrf = _get_csrf(client, f"/goals/{goal.id}")
        up_resp = client.post(
            f"/goals/{goal.id}/milestones/{m6.id}/reorder",
            data={"csrf_token": csrf, "direction": "up"},
            follow_redirects=True,
        )
        assert up_resp.status_code == 200
        db.session.expire_all()
        goal = db.session.get(Goal, goal.id)
        assert [m.id for m in goal.milestones] == [m1.id, m2.id, m3.id, m4.id, m6.id, m5.id]

        csrf = _get_csrf(client, f"/goals/{goal.id}")
        down_resp = client.post(
            f"/goals/{goal.id}/milestones/{m6.id}/reorder",
            data={"csrf_token": csrf, "direction": "down"},
            follow_redirects=True,
        )
        assert down_resp.status_code == 200
        db.session.expire_all()
        goal = db.session.get(Goal, goal.id)
        assert [m.id for m in goal.milestones] == [m1.id, m2.id, m3.id, m4.id, m5.id, m6.id]

        # 5. Delete the 6th milestone and confirm 40% progress is restored
        csrf = _get_csrf(client, f"/goals/{goal.id}")
        del_resp = client.post(
            f"/goals/{goal.id}/milestones/{m6.id}/delete",
            data={"csrf_token": csrf},
            follow_redirects=True,
        )
        assert del_resp.status_code == 200
        db.session.expire_all()
        assert db.session.get(GoalMilestone, m6.id) is None
        goal = db.session.get(Goal, goal.id)
        assert goal.milestone_stats == {"total": 5, "completed": 2, "progress_pct": 40}


def test_goal_ecosystem_connections_render_all_five_sections(client, app):
    with app.app_context():
        user = _register_and_login(client, email="ecosystem@example.com")
        identity = create_identity(
            user.id,
            name="I am a disciplined engineer",
            category="learning",
            why_it_matters="Master craft through steady practice",
        )
        today = date.today()
        now = datetime.now(timezone.utc)

        # Create Goal
        csrf = _get_csrf(client, "/goals/new")
        client.post(
            "/goals/new",
            data={
                "csrf_token": csrf,
                "title": "Master Flask Backend Architecture",
                "horizon": "medium_term",
                "category": "learning",
                "priority": "high",
                "status": "active",
                "identity_id": str(identity.id),
            },
            follow_redirects=True,
        )
        goal = db.session.scalar(select(Goal).where(Goal.user_id == user.id))
        assert goal is not None

        # 1. Habit connected via route
        habit = create_habit(
            user.id,
            title="Study Flask patterns 30m",
            habit_type="duration",
            target_value=30,
            target_unit="minutes",
            minimum_version="Read 1 section of docs",
            identity_id=identity.id,
        )
        csrf = _get_csrf(client, f"/goals/{goal.id}")
        link_habit_resp = client.post(
            f"/goals/{goal.id}/habits/link",
            data={"csrf_token": csrf, "habit_id": str(habit.id)},
            follow_redirects=True,
        )
        assert link_habit_resp.status_code == 200

        # 2. Skill created and connected via route
        skill_csrf = _get_csrf(client, "/goals/skills")
        client.post(
            "/goals/skills",
            data={
                "csrf_token": skill_csrf,
                "name": "SQLAlchemy Modeling",
                "category": "learning",
                "identity_id": str(identity.id),
                "goal_id": "0",
                "description": "Design normalized relational schemas and migrations",
            },
            follow_redirects=True,
        )
        skill = db.session.scalar(select(Skill).where(Skill.user_id == user.id))
        assert skill is not None

        csrf = _get_csrf(client, f"/goals/{goal.id}")
        link_skill_resp = client.post(
            f"/goals/{goal.id}/skills/link",
            data={"csrf_token": csrf, "skill_id": str(skill.id)},
            follow_redirects=True,
        )
        assert link_skill_resp.status_code == 200

        # 3. DailyTask connected to goal (requires original_scheduled_date)
        task = DailyTask(
            user_id=user.id,
            identity_id=identity.id,
            goal_id=goal.id,
            title="Refactor goal service queries",
            scheduled_date=today,
            original_scheduled_date=today,
            priority="high",
            status="pending",
        )
        db.session.add(task)

        # 4. FocusSessions connected to goal (work + break to confirm break exclusion)
        work_session = FocusSession(
            user_id=user.id,
            identity_id=identity.id,
            goal_id=goal.id,
            habit_id=habit.id,
            session_type="custom",
            session_date=today,
            intention_note="Design goal and skill association schema",
            planned_minutes=50,
            actual_minutes=50,
            started_at=now - timedelta(minutes=50),
            ended_at=now,
            status="completed",
            outcome_note="Completed schema and constraints",
        )
        break_session = FocusSession(
            user_id=user.id,
            goal_id=goal.id,
            session_type="short_break",
            session_date=today,
            intention_note="Stretch break",
            planned_minutes=5,
            actual_minutes=5,
            started_at=now - timedelta(minutes=5),
            ended_at=now,
            status="completed",
        )
        db.session.add_all([work_session, break_session])

        # 5. LearningRecord connected to goal
        learning_rec = LearningRecord(
            user_id=user.id,
            identity_id=identity.id,
            goal_id=goal.id,
            habit_id=habit.id,
            subject="Backend Engineering",
            topic="SQLAlchemy Many-to-Many Associations",
            learning_source="SQLAlchemy 2.0 Documentation",
            related_skills="SQLAlchemy Modeling",
            completion_date=today,
        )
        db.session.add(learning_rec)
        db.session.commit()

        # Verify all 5 sections render on /goals/<id>
        detail_resp = client.get(f"/goals/{goal.id}")
        assert detail_resp.status_code == 200
        html = detail_resp.get_data(as_text=True)
        assert "Study Flask patterns 30m" in html
        assert "Refactor goal service queries" in html
        assert "SQLAlchemy Modeling" in html
        assert "Design goal and skill association schema" in html
        assert "50" in html
        assert "SQLAlchemy Many-to-Many Associations" in html

        # Verify unlinking habit and skill leaves the underlying records intact
        csrf = _get_csrf(client, f"/goals/{goal.id}")
        unlink_h = client.post(
            f"/goals/{goal.id}/habits/{habit.id}/unlink",
            data={"csrf_token": csrf},
            follow_redirects=True,
        )
        assert unlink_h.status_code == 200

        csrf = _get_csrf(client, f"/goals/{goal.id}")
        unlink_s = client.post(
            f"/goals/{goal.id}/skills/{skill.id}/unlink",
            data={"csrf_token": csrf},
            follow_redirects=True,
        )
        assert unlink_s.status_code == 200

        db.session.expire_all()
        refreshed_goal = db.session.get(Goal, goal.id)
        assert refreshed_goal.habits == []
        assert refreshed_goal.skills == []
        assert db.session.get(Habit, habit.id) is not None
        assert db.session.get(Skill, skill.id) is not None


def test_skill_evidence_assessment_and_no_auto_promotion(client, app):
    with app.app_context():
        user = _register_and_login(client, email="skills-evidence@example.com")
        identity = create_identity(
            user.id,
            name="I am a systems programmer",
            category="learning",
            why_it_matters="Write dependable backend code",
        )
        today = date.today()
        now = datetime.now(timezone.utc)

        csrf = _get_csrf(client, "/goals/new")
        client.post(
            "/goals/new",
            data={
                "csrf_token": csrf,
                "title": "Build Production Flask Services",
                "horizon": "medium_term",
                "category": "learning",
                "priority": "high",
                "status": "active",
                "identity_id": str(identity.id),
            },
            follow_redirects=True,
        )
        goal = db.session.scalar(select(Goal).where(Goal.user_id == user.id))

        # Create skill linked to goal
        skill_csrf = _get_csrf(client, "/goals/skills")
        create_skill_resp = client.post(
            "/goals/skills",
            data={
                "csrf_token": skill_csrf,
                "name": "Backend Development",
                "category": "learning",
                "identity_id": str(identity.id),
                "goal_id": str(goal.id),
                "description": "API design, database modeling, security, and testing",
            },
            follow_redirects=True,
        )
        assert create_skill_resp.status_code == 200

        skill = db.session.scalar(select(Skill).where(Skill.user_id == user.id))
        assert skill is not None
        assert skill.current_level == "not_assessed"
        assert skill.last_assessed_at is None

        # High activity volume across Habits, Tasks, Focus Sessions, and Learning Records
        habit = create_habit(
            user.id,
            title="Daily coding practice",
            habit_type="duration",
            target_value=60,
            target_unit="minutes",
            minimum_version="15m code",
            identity_id=identity.id,
        )
        goal.habits.append(habit)
        for day_offset in range(5):
            db.session.add(
                HabitLog(
                    habit_id=habit.id,
                    user_id=user.id,
                    log_date=today - timedelta(days=day_offset),
                    status="completed",
                    achieved_value=60.0,
                    habit_type_snapshot=habit.habit_type,
                    target_snapshot_value=habit.target_value,
                    target_snapshot_unit=habit.target_unit,
                    minimum_version_snapshot=habit.minimum_version,
                )
            )
            db.session.add(
                DailyTask(
                    user_id=user.id,
                    identity_id=identity.id,
                    goal_id=goal.id,
                    title=f"Completed backend task {day_offset}",
                    scheduled_date=today - timedelta(days=day_offset),
                    original_scheduled_date=today - timedelta(days=day_offset),
                    priority="medium",
                    status="completed",
                    completed_at=now,
                )
            )
            db.session.add(
                FocusSession(
                    user_id=user.id,
                    identity_id=identity.id,
                    goal_id=goal.id,
                    habit_id=habit.id,
                    session_type="custom",
                    session_date=today - timedelta(days=day_offset),
                    intention_note=f"Deep backend practice {day_offset}",
                    planned_minutes=120,
                    actual_minutes=120,
                    started_at=now - timedelta(hours=2),
                    ended_at=now,
                    status="completed",
                )
            )

        lr = LearningRecord(
            user_id=user.id,
            identity_id=identity.id,
            goal_id=goal.id,
            habit_id=habit.id,
            subject="Backend Engineering",
            topic="Session Security and CSRF Hardening",
            related_skills="Backend Development",
            completion_date=today,
        )
        db.session.add(lr)
        db.session.commit()

        # Verify activity volume NEVER auto-promotes skill.current_level from not_assessed
        db.session.expire_all()
        skill = db.session.get(Skill, skill.id)
        assert skill.current_level == "not_assessed"
        assert skill.last_assessed_at is None
        assert skill.assessments == []

        skill_page = client.get(f"/goals/skills/{skill.id}")
        assert skill_page.status_code == 200
        skill_html = skill_page.get_data(as_text=True)
        assert "Not Yet Assessed" in skill_html
        assert "600" in skill_html  # 5 * 120 supporting focus minutes
        assert "Session Security and CSRF Hardening" in skill_html

        # Reject empty evidence_summary with 400
        csrf = extract_csrf_token(skill_html)
        empty_resp = client.post(
            f"/goals/skills/{skill.id}",
            data={
                "csrf_token": csrf,
                "assessed_level": "developing",
                "assessed_date": today.isoformat(),
                "goal_id": str(goal.id),
                "learning_record_id": str(lr.id),
                "evidence_summary": "   ",
            },
        )
        assert empty_resp.status_code == 400
        db.session.expire_all()
        assert db.session.get(Skill, skill.id).current_level == "not_assessed"
        assert (
            db.session.scalars(
                select(SkillAssessment).where(SkillAssessment.skill_id == skill.id)
            ).all()
            == []
        )

        # Reject <10 character evidence_summary with 400
        short_resp = client.post(
            f"/goals/skills/{skill.id}",
            data={
                "csrf_token": csrf,
                "assessed_level": "developing",
                "assessed_date": today.isoformat(),
                "goal_id": str(goal.id),
                "learning_record_id": str(lr.id),
                "evidence_summary": "Too short",
            },
        )
        assert short_resp.status_code == 400
        db.session.expire_all()
        assert db.session.get(Skill, skill.id).current_level == "not_assessed"
        assert (
            db.session.scalars(
                select(SkillAssessment).where(SkillAssessment.skill_id == skill.id)
            ).all()
            == []
        )

        # Accept evidence-backed manual assessment
        valid_evidence_1 = (
            "Implemented goal/skill blueprints, CSRF protection, and relational migrations with unit tests."
        )
        assess_1_resp = client.post(
            f"/goals/skills/{skill.id}",
            data={
                "csrf_token": csrf,
                "assessed_level": "developing",
                "assessed_date": today.isoformat(),
                "goal_id": str(goal.id),
                "learning_record_id": str(lr.id),
                "evidence_summary": valid_evidence_1,
                "strengths_note": "Clean service-layer validation and ownership checks",
                "next_gap_note": "Write more complex query optimization benchmarks",
            },
            follow_redirects=True,
        )
        assert assess_1_resp.status_code == 200
        assert valid_evidence_1 in assess_1_resp.get_data(as_text=True)

        db.session.expire_all()
        skill = db.session.get(Skill, skill.id)
        assert skill.current_level == "developing"
        assert skill.last_assessed_at is not None
        assert len(skill.assessments) == 1
        first_a = skill.assessments[0]
        assert first_a.previous_level == "not_assessed"
        assert first_a.assessed_level == "developing"
        assert first_a.goal_id == goal.id
        assert first_a.learning_record_id == lr.id
        assert first_a.evidence_summary == valid_evidence_1
        assert first_a.strengths_note == "Clean service-layer validation and ownership checks"
        assert first_a.next_gap_note == "Write more complex query optimization benchmarks"

        # Second evidence-backed assessment records previous_level == "developing"
        csrf2 = _get_csrf(client, f"/goals/skills/{skill.id}")
        valid_evidence_2 = "Shipped end-to-end multi-user feature set with zero isolation bugs."
        assess_2_resp = client.post(
            f"/goals/skills/{skill.id}",
            data={
                "csrf_token": csrf2,
                "assessed_level": "competent",
                "assessed_date": today.isoformat(),
                "goal_id": str(goal.id),
                "learning_record_id": "0",
                "evidence_summary": valid_evidence_2,
            },
            follow_redirects=True,
        )
        assert assess_2_resp.status_code == 200

        db.session.expire_all()
        skill = db.session.get(Skill, skill.id)
        assert skill.current_level == "competent"
        assert len(skill.assessments) == 2
        latest_a = skill.assessments[0]
        assert latest_a.previous_level == "developing"
        assert latest_a.assessed_level == "competent"
        assert latest_a.evidence_summary == valid_evidence_2


def test_goals_milestones_links_and_skills_cross_user_404_isolation(client, app):
    with app.app_context():
        owner = _register_and_login(client, email="goal-owner@example.com")
        owner_identity = create_identity(
            owner.id,
            name="Owner Identity",
            category="learning",
            why_it_matters="Owner focus",
        )
        owner_habit = create_habit(
            owner.id,
            title="Owner Habit",
            habit_type="completion",
            minimum_version="5m",
            identity_id=owner_identity.id,
        )

        csrf = _get_csrf(client, "/goals/new")
        client.post(
            "/goals/new",
            data={
                "csrf_token": csrf,
                "title": "Owner Secret Goal",
                "horizon": "long_term",
                "category": "learning",
                "priority": "high",
                "status": "active",
                "identity_id": str(owner_identity.id),
                "initial_milestones": "Owner Milestone One",
            },
            follow_redirects=True,
        )
        owner_goal = db.session.scalar(select(Goal).where(Goal.user_id == owner.id))
        owner_milestone = owner_goal.milestones[0]

        skill_csrf = _get_csrf(client, "/goals/skills")
        client.post(
            "/goals/skills",
            data={
                "csrf_token": skill_csrf,
                "name": "Owner Secret Skill",
                "category": "learning",
                "identity_id": str(owner_identity.id),
                "goal_id": str(owner_goal.id),
            },
            follow_redirects=True,
        )
        owner_skill = db.session.scalar(select(Skill).where(Skill.user_id == owner.id))

        # Switch to another user
        _logout(client)
        other = _register_and_login(client, email="goal-other@example.com")
        other_csrf = _get_csrf(client, "/goals/new")
        client.post(
            "/goals/new",
            data={
                "csrf_token": other_csrf,
                "title": "Other User Own Goal",
                "horizon": "short_term",
                "category": "personal_growth",
                "priority": "medium",
                "status": "active",
                "identity_id": "0",
            },
            follow_redirects=True,
        )
        other_goal = db.session.scalar(select(Goal).where(Goal.user_id == other.id))

        # Lists do not leak owner's goals or skills
        assert "Owner Secret Goal" not in client.get("/goals/").get_data(as_text=True)
        assert "Owner Secret Skill" not in client.get("/goals/skills").get_data(as_text=True)

        csrf = _get_csrf(client, "/goals/")

        # Cross-user 404 on goal routes
        assert client.get(f"/goals/{owner_goal.id}").status_code == 404
        assert client.get(f"/goals/{owner_goal.id}/edit").status_code == 404
        assert (
            client.post(
                f"/goals/{owner_goal.id}/edit",
                data={
                    "csrf_token": csrf,
                    "title": "Hijacked Goal",
                    "horizon": "short_term",
                    "category": "learning",
                    "priority": "low",
                    "status": "active",
                    "identity_id": "0",
                },
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/goals/{owner_goal.id}/status",
                data={"csrf_token": csrf, "status": "abandoned"},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/goals/{owner_goal.id}/delete",
                data={"csrf_token": csrf},
            ).status_code
            == 404
        )

        # Cross-user 404 on milestone routes
        assert (
            client.post(
                f"/goals/{owner_goal.id}/milestones",
                data={"csrf_token": csrf, "title": "Injected Milestone"},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/goals/{owner_goal.id}/milestones/{owner_milestone.id}/toggle",
                data={"csrf_token": csrf, "evidence_note": "Tamper"},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/goals/{owner_goal.id}/milestones/{owner_milestone.id}/reorder",
                data={"csrf_token": csrf, "direction": "up"},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/goals/{owner_goal.id}/milestones/{owner_milestone.id}/delete",
                data={"csrf_token": csrf},
            ).status_code
            == 404
        )

        # Cross-user 404 on habit/skill link & unlink routes (both directions)
        assert (
            client.post(
                f"/goals/{owner_goal.id}/habits/link",
                data={"csrf_token": csrf, "habit_id": str(owner_habit.id)},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/goals/{other_goal.id}/habits/link",
                data={"csrf_token": csrf, "habit_id": str(owner_habit.id)},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/goals/{owner_goal.id}/habits/{owner_habit.id}/unlink",
                data={"csrf_token": csrf},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/goals/{owner_goal.id}/skills/link",
                data={"csrf_token": csrf, "skill_id": str(owner_skill.id)},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/goals/{other_goal.id}/skills/link",
                data={"csrf_token": csrf, "skill_id": str(owner_skill.id)},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/goals/{owner_goal.id}/skills/{owner_skill.id}/unlink",
                data={"csrf_token": csrf},
            ).status_code
            == 404
        )

        # Cross-user 404 on skill detail & assessment routes
        assert client.get(f"/goals/skills/{owner_skill.id}").status_code == 404
        assert (
            client.post(
                f"/goals/skills/{owner_skill.id}",
                data={
                    "csrf_token": csrf,
                    "assessed_level": "advanced",
                    "assessed_date": date.today().isoformat(),
                    "goal_id": "0",
                    "learning_record_id": "0",
                    "evidence_summary": "Attempting unauthorized skill assessment update.",
                },
            ).status_code
            == 404
        )

        # Verify owner data was not altered
        db.session.expire_all()
        assert db.session.get(Goal, owner_goal.id).title == "Owner Secret Goal"
        assert db.session.get(GoalMilestone, owner_milestone.id).is_completed is False
        assert db.session.get(Skill, owner_skill.id).current_level == "not_assessed"
        assert db.session.get(Goal, other_goal.id).habits == []
        assert db.session.get(Goal, other_goal.id).skills == []
