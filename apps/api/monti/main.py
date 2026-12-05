"""Local teaching prototype with optional school authentication."""
from hashlib import sha256
from math import isclose
from secrets import token_urlsafe, compare_digest
from uuid import uuid4
import os
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy import text

from .database import (
    Attempt,
    Enrollment,
    ExplanationTurn,
    Lab,
    RecordedEvent,
    ReviewRecord,
    Run,
    ScoreSnapshot,
    User,
    connect,
    now,
)
from .generation import generate, validate_launch
from .physics import learning_evidence_score, solve
from .scoring import score_comprehension, score_procedure
from .schemas import (
    CorpusQueryRequest,
    CorpusQueryResponse,
    EventBatch,
    Explanation,
    JoinRequest,
    LabRequest,
    LaunchState,
    Submission,
    TeacherReview,
)
from .storage import deployment_mode, is_postgresql, storage_backend
from .corpus.access import filter_hits_for_role
from .corpus.ready import rag_ready
from .corpus.retrieve import retrieve
from .auth.deps import (
    bearer_token,
    google_allowed_domain,
    google_login_configured,
    require_teacher_subject,
    school_auth_enabled,
    resolve_teacher_subject,
    teacher_subject_ids,
)
from .auth.scope import attempts_in_teacher_scope
from .auth.router import create_auth_router
from .auth.sessions import resolve_session


def create_app(database_url=None):
    sessions = connect(database_url)
    app = FastAPI(
        title='MONTI · integración local',
        version='1.1.0',
        description='Laboratorio local. Autenticación escolar opcional vía MONTI_FEATURE_SCHOOL_AUTH.',
    )
    app.state.session_factory = sessions
    app.state.database_url = database_url or os.getenv('MONTI_DATABASE_URL', 'sqlite:///./monti.sqlite3')
    app.add_middleware(
        CORSMiddleware,
        allow_origins=os.getenv('MONTI_CORS_ORIGINS', 'http://localhost:5173,http://127.0.0.1:5173').split(','),
        allow_methods=['GET', 'POST', 'PATCH', 'DELETE', 'OPTIONS'],
        allow_headers=['Content-Type', 'Authorization', 'X-Attempt-Token', 'X-Teacher-Key'],
    )
    app.include_router(create_auth_router())

    def db():
        with sessions() as session:
            try:
                yield session
            except IntegrityError as e:
                session.rollback()
                raise HTTPException(409, 'Escritura concurrente: reintenta la misma solicitud.') from e

    def teacher_user(
        request: Request,
        session=Depends(db),
        authorization: str | None = Header(default=None),
        x_teacher_key: str = Header(default=''),
    ) -> User | None:
        if school_auth_enabled():
            token = bearer_token(authorization)
            if not token:
                raise HTTPException(401, 'Debes iniciar sesión.')
            user = resolve_session(session, token)
            if not user or user.role not in {'admin', 'teacher'}:
                raise HTTPException(403, 'Se requiere rol docente o administrador.')
            _set_pg_session_context(session, user)
            return user
        expected = os.getenv('MONTI_DEV_TEACHER_KEY', 'monti-local-teacher')
        if not compare_digest(x_teacher_key, expected):
            raise HTTPException(403, 'Se requiere la clave docente de desarrollo.')
        return None

    def get_lab(session, code):
        lab = session.get(Lab, code)
        if not lab:
            raise HTTPException(404, 'Actividad no encontrada.')
        return lab

    def _set_pg_session_context(session, user: User | None) -> None:
        if not user or not is_postgresql(app.state.database_url):
            return
        try:
            session.execute(text("SELECT set_config('app.user_id', :uid, true)"), {'uid': user.id})
            session.execute(text("SELECT set_config('app.role', :role, true)"), {'role': user.role})
        except Exception:
            # RLS GUCs are best-effort; API filters remain authoritative.
            pass

    def owned(session, attempt_id, token, authorization: str | None = None):
        attempt = session.get(Attempt, attempt_id)
        if not attempt or not compare_digest(attempt.token_hash, sha256(token.encode()).hexdigest()):
            raise HTTPException(403, 'Sesión de estudiante no válida.')
        if school_auth_enabled() and authorization:
            bearer = bearer_token(authorization)
            if bearer:
                user = resolve_session(session, bearer)
                if user and user.role == 'student' and attempt.user_id and attempt.user_id != user.id:
                    raise HTTPException(403, 'Este intento no te pertenece.')
                if user:
                    _set_pg_session_context(session, user)
        return attempt

    def runs_for(session, attempt):
        return list(session.scalars(select(Run).where(Run.attempt_id == attempt.id)))

    def lab_versions(lab: Lab) -> tuple[str, str, str]:
        public = (lab.data or {}).get('public') or {}
        schema = str(public.get('schema_version') or '').strip() or '0.1'
        rubric = str(public.get('rubric_version') or '').strip() or '45-v1'
        policy = str(
            public.get('attempt_policy_version')
            or ((public.get('attempt_policy') or {}).get('version'))
            or ''
        ).strip() or '1.0'
        return schema, rubric, policy

    def explanation_entries(session, attempt):
        turns = list(
            session.scalars(
                select(ExplanationTurn)
                .where(ExplanationTurn.attempt_id == attempt.id)
                .order_by(ExplanationTurn.seq)
            )
        )
        if turns:
            return [
                {
                    'seq': t.seq,
                    'role': t.role,
                    'text': t.text,
                    'received_at': t.created_at.isoformat() if t.created_at else None,
                }
                for t in turns
            ]
        # Dual-read legacy JSON during transition
        legacy = attempt.explanations or []
        return [
            {
                'seq': i,
                'role': 'student',
                'text': item.get('text', ''),
                'received_at': item.get('received_at'),
            }
            for i, item in enumerate(legacy, start=1)
            if isinstance(item, dict)
        ]

    def mark_score_pending(attempt):
        if attempt.final_run_id and attempt.score_status == 'scored':
            attempt.score_status = 'pending'

    def report(session, attempt):
        lab = session.get(Lab, attempt.lab_id)
        schema_version, rubric_version, attempt_policy_version = lab_versions(lab) if lab else ('0.1', '45-v1', '1.0')
        runs = runs_for(session, attempt)
        events = list(session.scalars(select(RecordedEvent).where(RecordedEvent.attempt_id == attempt.id).order_by(RecordedEvent.id)))
        evidence = [e.data for e in events]
        explanations = explanation_entries(session, attempt)
        final = session.get(Run, attempt.final_run_id) if attempt.final_run_id else None
        physical = 9 if final and final.passed else (0 if final else None)
        penalties = sum(r.penalized for r in runs)
        learning = learning_evidence_score(penalties)
        if final is None:
            procedure = comprehension = None
        else:
            procedure = score_procedure(evidence)
            comprehension = score_comprehension(explanations)
        scores = {
            'procedure': procedure,
            'comprehension': comprehension,
            'physical': physical,
            'learning_evidence': learning if final is not None else None,
        }
        total = round(sum(scores.values()), 2) if all(v is not None for v in scores.values()) else None
        if attempt.score_status in {'scored', 'pending'}:
            status = attempt.score_status
        else:
            status = 'scored' if total is not None else 'pending'
        result = solve(LaunchState(**final.initial)) if final else None
        summary = (
            f'Realizó {len(runs)} lanzamientos. Se registraron {penalties} fallos o reinicios '
            f'pedagógicos computables y {len(explanations)} explicaciones. '
            'Puntaje emitido por MONTI para carga en registros (casilla Saber); '
            'contraste Ser/Hacer fuera del laboratorio.'
        )
        if final:
            summary += ' El último resultado entregado ' + ('alcanzó el objetivo.' if final.passed else 'quedó fuera de la tolerancia.')
        snapshots = list(
            session.scalars(
                select(ScoreSnapshot)
                .where(ScoreSnapshot.attempt_id == attempt.id)
                .order_by(ScoreSnapshot.created_at)
            )
        )
        review_rows = list(
            session.scalars(
                select(ReviewRecord)
                .where(ReviewRecord.attempt_id == attempt.id)
                .order_by(ReviewRecord.created_at)
            )
        )
        score_history = [
            {
                'id': s.id,
                'procedure': s.procedure,
                'comprehension': s.comprehension,
                'physical': s.physical,
                'learning_evidence': s.learning_evidence,
                'total': s.total,
                'rubric_version': s.rubric_version,
                'attempt_policy_version': s.attempt_policy_version,
                'source': s.source,
                'created_at': s.created_at.isoformat() if s.created_at else None,
            }
            for s in snapshots
        ]
        review_history = [
            {
                'id': r.id,
                'reason': r.reason,
                'reviewer_user_id': r.reviewer_user_id,
                'scores': r.scores,
                'evidence_refs': r.evidence_refs,
                'created_at': r.created_at.isoformat() if r.created_at else None,
            }
            for r in review_rows
        ]
        # Dual-read legacy reviews JSON if table empty
        if not review_history and attempt.reviews:
            review_history = [
                {
                    'id': None,
                    'reason': item.get('reason'),
                    'reviewer_user_id': None,
                    'scores': {
                        k: item.get(k) for k in ('procedure', 'comprehension') if item.get(k) is not None
                    } or None,
                    'evidence_refs': {
                        k: item.get(k)
                        for k in ('run_id', 'explanation_count', 'event_count')
                        if item.get(k) is not None
                    } or None,
                    'created_at': item.get('reviewed_at'),
                }
                for item in attempt.reviews
                if isinstance(item, dict)
            ]
        return {
            'id': attempt.id, 'alias': attempt.alias, 'lab_id': attempt.lab_id, 'phase': attempt.phase,
            'run_count': len(runs), 'event_count': len(events), 'penalized_runs': penalties,
            'scores': scores, 'total': total, 'max_score': 45,
            'schema_version': schema_version,
            'rubric_version': rubric_version,
            'attempt_policy_version': attempt_policy_version,
            'status': status, 'result': result,
            'passed': final.passed if final else None, 'summary': summary,
            'explanations': explanations,
            'turns': explanations,
            'reviews': attempt.reviews,
            'review_history': review_history,
            'score_history': score_history,
            'evidence': evidence,
            'submitted_state': final.initial if final else None,
        }

    @app.get('/api/health')
    def health(session=Depends(db)):
        enabled = school_auth_enabled()
        google_on = google_login_configured()
        url = app.state.database_url
        storage = storage_backend(url)
        mode = deployment_mode(url=url, school_auth=enabled)
        return {
            'status': 'ok',
            'mode': 'school-auth' if enabled else 'local-prototype',
            'deployment_mode': mode,
            'storage': storage,
            'school_auth': enabled,
            'google_login': google_on,
            'google_allowed_domain': google_allowed_domain() if google_on or enabled else None,
            'rag': rag_ready(session),
            'generative_tutor': False,
            'voice': 'browser',
            'generative_voice': False,
        }

    @app.post('/api/corpus/query', response_model=CorpusQueryResponse)
    def corpus_query(
        body: CorpusQueryRequest,
        session=Depends(db),
        authorization: str | None = Header(default=None),
        x_teacher_key: str = Header(default=''),
    ):
        role: str | None = None
        if school_auth_enabled():
            token = bearer_token(authorization)
            if not token:
                raise HTTPException(401, 'Debes iniciar sesión.')
            user = resolve_session(session, token)
            if not user:
                raise HTTPException(401, 'Sesión no válida.')
            role = user.role
        else:
            expected = os.getenv('MONTI_DEV_TEACHER_KEY', 'monti-local-teacher')
            if x_teacher_key and compare_digest(x_teacher_key, expected):
                role = 'teacher'
            else:
                # Anonymous demo query: treat as student (no resolutions)
                role = 'student'
        ready = rag_ready(session)
        if not ready:
            return {'rag_ready': False, 'results': []}
        hits = retrieve(session, body.q, limit=body.limit)
        hits = filter_hits_for_role(hits, role)
        return {'rag_ready': True, 'results': hits}

    @app.get('/api/teacher/labs')
    def labs(session=Depends(db), actor: User | None = Depends(teacher_user)):
        rows = list(session.scalars(select(Lab).order_by(Lab.created_at.desc())))
        if school_auth_enabled() and actor and actor.role == 'teacher':
            allowed = set(teacher_subject_ids(session, actor))
            rows = [l for l in rows if l.subject_id is None or l.subject_id in allowed]
        return [{'id': l.id, 'published': l.published, 'grade_id': l.grade_id, 'subject_id': l.subject_id, **l.data['public']} for l in rows]

    @app.post('/api/teacher/labs', status_code=201)
    def new_lab(request: LabRequest, session=Depends(db), actor: User | None = Depends(teacher_user)):
        subject_id = request.subject_id
        if school_auth_enabled() and actor and actor.role == 'teacher':
            subject_id = resolve_teacher_subject(session, actor, request.subject_id)
        lab = Lab(
            id=uuid4().hex[:10],
            data=generate(request),
            grade_id=request.grade_id,
            subject_id=subject_id,
        )
        session.add(lab)
        session.commit()
        return {'id': lab.id, 'published': lab.published, 'grade_id': lab.grade_id, 'subject_id': lab.subject_id, **lab.data['public']}

    @app.post('/api/teacher/labs/{code}/publish')
    def publish(code: str, session=Depends(db), actor: User | None = Depends(teacher_user)):
        lab = get_lab(session, code)
        if school_auth_enabled() and actor and actor.role == 'teacher':
            require_teacher_subject(session, actor, lab.subject_id)
        public = dict((lab.data or {}).get('public') or {})
        if not str(public.get('schema_version') or '').strip():
            public['schema_version'] = '0.1'
        if not str(public.get('rubric_version') or '').strip():
            public['rubric_version'] = '45-v1'
        if not str(public.get('attempt_policy_version') or '').strip():
            policy = public.get('attempt_policy') or {}
            public['attempt_policy_version'] = str(policy.get('version') or '1.0')
        lab.data = {**(lab.data or {}), 'public': public, 'private': (lab.data or {}).get('private')}
        lab.published = True
        session.commit()
        return {'id': lab.id, 'published': True}

    @app.get('/api/labs/{code}')
    def public_lab(code: str, session=Depends(db)):
        lab = get_lab(session, code)
        return {'id': code, 'published': lab.published, 'spec': lab.data['public'] if lab.published else None}

    @app.post('/api/labs/{code}/join', status_code=201)
    def join(
        code: str,
        request: JoinRequest,
        session=Depends(db),
        authorization: str | None = Header(default=None),
    ):
        lab = get_lab(session, code)
        if not lab.published:
            raise HTTPException(409, 'La profesora todavía está preparando la actividad.')
        token = token_urlsafe(32)
        if school_auth_enabled():
            bearer = bearer_token(authorization)
            if not bearer:
                raise HTTPException(401, 'Debes iniciar sesión.')
            user = resolve_session(session, bearer)
            if not user or user.role not in {'student', 'admin'}:
                raise HTTPException(403, 'Se requiere una cuenta de alumno.')
            if not request.enrollment_id:
                raise HTTPException(422, 'Indica la matrícula (enrollment_id).')
            enrollment = session.get(Enrollment, request.enrollment_id)
            if not enrollment or not enrollment.is_active:
                raise HTTPException(403, 'Matrícula no válida.')
            if user.role == 'student' and enrollment.student_user_id != user.id:
                raise HTTPException(403, 'La matrícula no te pertenece.')
            if lab.grade_id and enrollment.grade_id != lab.grade_id:
                raise HTTPException(403, 'La matrícula no corresponde al grado de la actividad.')
            if lab.subject_id and enrollment.subject_id != lab.subject_id:
                raise HTTPException(403, 'La matrícula no corresponde a la asignatura de la actividad.')
            alias = user.display_name[:40]
            attempt = Attempt(
                id=str(uuid4()),
                lab_id=code,
                alias=alias,
                token_hash=sha256(token.encode()).hexdigest(),
                user_id=user.id,
                enrollment_id=enrollment.id,
            )
        else:
            if not request.alias or not request.alias.strip():
                raise HTTPException(422, 'Escribe un alias de prueba.')
            attempt = Attempt(
                id=str(uuid4()),
                lab_id=code,
                alias=request.alias.strip(),
                token_hash=sha256(token.encode()).hexdigest(),
            )
        session.add(attempt)
        session.commit()
        return {'id': attempt.id, 'token': token, 'phase': attempt.phase}

    @app.post('/api/attempts/{attempt_id}/evaluate')
    def start_evaluation(
        attempt_id: str,
        session=Depends(db),
        x_attempt_token: str = Header(default=''),
        authorization: str | None = Header(default=None),
    ):
        attempt = owned(session, attempt_id, x_attempt_token, authorization)
        attempt.phase = 'evaluation'
        session.commit()
        return {'phase': attempt.phase}

    @app.post('/api/attempts/{attempt_id}/events')
    def events(
        attempt_id: str,
        batch: EventBatch,
        session=Depends(db),
        x_attempt_token: str = Header(default=''),
        authorization: str | None = Header(default=None),
    ):
        attempt = owned(session, attempt_id, x_attempt_token, authorization)
        spec = get_lab(session, attempt.lab_id).data['public']
        accepted = []
        for event in batch.events:
            payload = event.model_dump(mode='json')
            existing = session.scalar(select(RecordedEvent).where(RecordedEvent.attempt_id == attempt.id, RecordedEvent.event_id == str(event.id)))
            if existing:
                if existing.data != payload:
                    raise HTTPException(409, 'Un ID de evento no puede cambiar su contenido.')
                accepted.append(str(event.id))
                continue
            run = session.get(Run, str(event.run_id)) if event.run_id else None
            if run and run.attempt_id != attempt.id:
                raise HTTPException(403, 'El lanzamiento pertenece a otra sesión.')
            if event.kind == 'launch':
                if run:
                    raise HTTPException(409, 'Lanzamiento ya registrado con otro evento.')
                try:
                    validate_launch(event.state, spec)
                except ValueError as e:
                    raise HTTPException(422, str(e)) from e
                session.add(Run(id=str(event.run_id), attempt_id=attempt.id, initial=event.state.model_dump(), phase=attempt.phase))
            elif event.kind in {'landed', 'invalidated'}:
                if not run:
                    raise HTTPException(409, 'Primero debe registrarse el lanzamiento.')
                if event.kind == 'invalidated':
                    run.invalid = True
                else:
                    run.landed = True
                    expected = solve(LaunchState(**run.initial))
                    if event.observed_range_m is not None and not isclose(event.observed_range_m, expected['range_m'], abs_tol=.05):
                        run.invalid = True
            elif event.kind in {'reset', 'erase'}:
                for active in runs_for(session, attempt):
                    if not active.checked and not active.abandoned:
                        active.abandoned = True
                        if active.phase == 'evaluation' and not event.technical_failure:
                            active.penalized = True
            if event.kind == 'invalidated' and event.technical_failure and run:
                run.penalized = False
            session.add(RecordedEvent(attempt_id=attempt.id, event_id=str(event.id), data=payload))
            session.flush()
            accepted.append(str(event.id))
        if accepted:
            mark_score_pending(attempt)
        try:
            session.commit()
        except IntegrityError as e:
            session.rollback()
            raise HTTPException(409, 'Eventos concurrentes: reintenta el mismo lote.') from e
        return {'accepted': accepted}

    @app.post('/api/attempts/{attempt_id}/submit')
    def submit(
        attempt_id: str,
        submission: Submission,
        session=Depends(db),
        x_attempt_token: str = Header(default=''),
        authorization: str | None = Header(default=None),
    ):
        attempt = owned(session, attempt_id, x_attempt_token, authorization)
        run = session.get(Run, str(submission.run_id))
        if not run or run.attempt_id != attempt.id:
            raise HTTPException(404, 'Lanzamiento no encontrado.')
        if attempt.phase != 'evaluation' or run.phase != 'evaluation':
            raise HTTPException(409, 'Inicia la evaluación y realiza un lanzamiento nuevo.')
        if not run.landed or run.invalid or run.abandoned:
            raise HTTPException(409, 'Entrega un lanzamiento finalizado, válido y sin reiniciar.')
        lab = get_lab(session, attempt.lab_id)
        spec = lab.data['public']
        _, rubric_version, attempt_policy_version = lab_versions(lab)
        first_emit = not run.checked
        if first_emit:
            value = solve(LaunchState(**run.initial))['range_m']
            run.passed = abs(value - spec['target_m']) <= spec['tolerance_m'] + 1e-9
            run.checked = True
            run.penalized = not run.passed
            attempt.final_run_id = run.id
        data = report(session, attempt)
        if first_emit:
            session.add(
                ScoreSnapshot(
                    id=str(uuid4()),
                    attempt_id=attempt.id,
                    procedure=data['scores']['procedure'],
                    comprehension=data['scores']['comprehension'],
                    physical=data['scores']['physical'],
                    learning_evidence=data['scores']['learning_evidence'],
                    total=data['total'],
                    rubric_version=rubric_version,
                    attempt_policy_version=attempt_policy_version,
                    source='monti_emit',
                )
            )
            attempt.score_status = 'scored'
            session.commit()
            return report(session, attempt)
        return data

    @app.post('/api/attempts/{attempt_id}/explanations')
    def explain(
        attempt_id: str,
        explanation: Explanation,
        session=Depends(db),
        x_attempt_token: str = Header(default=''),
        authorization: str | None = Header(default=None),
    ):
        attempt = owned(session, attempt_id, x_attempt_token, authorization)
        last_seq = session.scalar(
            select(ExplanationTurn.seq)
            .where(ExplanationTurn.attempt_id == attempt.id)
            .order_by(ExplanationTurn.seq.desc())
            .limit(1)
        )
        seq = (last_seq or 0) + 1
        if last_seq is None and attempt.explanations:
            seq = len(attempt.explanations) + 1
        turn = ExplanationTurn(
            id=str(uuid4()),
            attempt_id=attempt.id,
            seq=seq,
            role='student',
            text=explanation.text,
        )
        session.add(turn)
        attempt.explanations = [
            *attempt.explanations,
            {'text': explanation.text, 'received_at': now().isoformat(), 'seq': seq},
        ]
        mark_score_pending(attempt)
        session.commit()
        return {'saved': True, 'seq': seq}

    @app.get('/api/attempts/{attempt_id}/prompt')
    def prompt(
        attempt_id: str,
        session=Depends(db),
        x_attempt_token: str = Header(default=''),
        authorization: str | None = Header(default=None),
    ):
        attempt = owned(session, attempt_id, x_attempt_token, authorization)
        count = len(runs_for(session, attempt))
        prompts = [
            '¿Qué variable vas a cambiar primero y qué efecto esperas sobre el alcance?',
            '¿Cómo se compara la trayectoria observada con tu predicción inicial?',
            '¿Qué cambió entre tus lanzamientos y qué evidencia explica esa diferencia?',
            '¿Qué diferencias esperas entre lanzar a 30° y a 60° con la misma rapidez? Justifica tu predicción.',
        ]
        return {'mode': 'rule-based-guide', 'text': prompts[min(count, 3)], 'source': 'racso-2009-ch8'}

    @app.get('/api/attempts/{attempt_id}/report')
    def student_report(
        attempt_id: str,
        session=Depends(db),
        x_attempt_token: str = Header(default=''),
        authorization: str | None = Header(default=None),
    ):
        return report(session, owned(session, attempt_id, x_attempt_token, authorization))

    def report_text(data):
        labels = {
            'procedure': 'Procedimiento /18',
            'comprehension': 'Comprensión /14',
            'physical': 'Resultado físico /9',
            'learning_evidence': 'Evidencia de aprendizaje /4',
        }
        result_lines = []
        if data['result']:
            s, r = data['submitted_state'], data['result']
            result_lines = [f"Condiciones entregadas: rapidez {s['speed_m_s']} m/s; ángulo {s['angle_deg']}°; altura {s['height_m']} m.",
                            f"Alcance: {r['range_m']:.3f} m. Tiempo: {r['flight_time_s']:.3f} s. Altura máxima: {r['max_height_m']:.3f} m."]
        evidence_kinds = sorted({e.get('kind') for e in data.get('evidence') or [] if e.get('kind')})
        text = '\n'.join([
            'MONTI · Informe por alumno (casilla Saber /45)',
            f"Estudiante: {data['alias']}",
            f"Actividad: {data['lab_id']}",
            f"Rúbrica: {data.get('rubric_version', '45-v1')} · Política: {data.get('attempt_policy_version', '1.0')}",
            data['summary'],
            f"Puntaje MONTI (cargar a registros): {data['total'] if data['total'] is not None else 'Pendiente'} / 45",
            *result_lines,
            *[f'{labels.get(key, key)}: {value if value is not None else "Pendiente"}' for key, value in data['scores'].items()],
            'Evidencia de acciones (kinds): ' + (', '.join(evidence_kinds) if evidence_kinds else 'ninguna'),
            'Última explicación: ' + (data['explanations'][-1]['text'] if data['explanations'] else 'Sin explicación registrada.'),
            'Nota: contraste Ser/Hacer fuera del laboratorio; este informe no exige override en el producto.',
        ])
        return text

    @app.get('/api/attempts/{attempt_id}/report.txt', response_class=PlainTextResponse)
    def export(
        attempt_id: str,
        session=Depends(db),
        x_attempt_token: str = Header(default=''),
        authorization: str | None = Header(default=None),
    ):
        data = report(session, owned(session, attempt_id, x_attempt_token, authorization))
        return PlainTextResponse(report_text(data), headers={'Content-Disposition': f'attachment; filename="monti-{attempt_id}.txt"'})

    @app.get('/api/teacher/labs/{code}/report.txt', response_class=PlainTextResponse)
    def class_export(code: str, session=Depends(db), actor: User | None = Depends(teacher_user)):
        lab = get_lab(session, code)
        if school_auth_enabled() and actor:
            attempt_rows = attempts_in_teacher_scope(session, actor, lab)
        else:
            attempt_rows = list(session.scalars(select(Attempt).where(Attempt.lab_id == code)))
        rows = [report_text(report(session, a)) for a in attempt_rows]
        text = f"MONTI · {lab.data['public']['course']}\n{lab.data['public']['instruction']}\n\n" + '\n\n'.join(rows)
        return PlainTextResponse(text, headers={'Content-Disposition': f'attachment; filename="monti-curso-{lab.id}.txt"'})

    @app.get('/api/teacher/labs/{code}/results')
    def results(code: str, session=Depends(db), actor: User | None = Depends(teacher_user)):
        lab = get_lab(session, code)
        if school_auth_enabled() and actor:
            attempt_rows = attempts_in_teacher_scope(session, actor, lab)
        else:
            attempt_rows = list(session.scalars(select(Attempt).where(Attempt.lab_id == code)))
        return [report(session, a) for a in attempt_rows]

    @app.post('/api/teacher/attempts/{attempt_id}/review')
    def review(attempt_id: str, value: TeacherReview, session=Depends(db), actor: User | None = Depends(teacher_user)):
        attempt = session.get(Attempt, attempt_id)
        if not attempt or not attempt.final_run_id:
            raise HTTPException(409, 'El estudiante todavía no entregó un resultado.')
        lab = get_lab(session, attempt.lab_id)
        if school_auth_enabled() and actor and actor.role == 'teacher':
            scoped = attempts_in_teacher_scope(session, actor, lab)
            if attempt.id not in {a.id for a in scoped}:
                raise HTTPException(403, 'Este intento está fuera de tu alcance.')
        event_count = len(list(session.scalars(select(RecordedEvent.id).where(RecordedEvent.attempt_id == attempt.id))))
        turn_count = len(explanation_entries(session, attempt))
        evidence_refs = {
            'run_id': attempt.final_run_id,
            'explanation_count': turn_count,
            'event_count': event_count,
        }
        session.add(
            ReviewRecord(
                id=str(uuid4()),
                attempt_id=attempt.id,
                reviewer_user_id=actor.id if actor else None,
                reason=value.reason,
                scores={'procedure': value.procedure, 'comprehension': value.comprehension},
                evidence_refs=evidence_refs,
            )
        )
        attempt.reviews = [
            *attempt.reviews,
            {
                **value.model_dump(),
                'reviewed_at': now().isoformat(),
                **evidence_refs,
            },
        ]
        session.commit()
        return report(session, attempt)

    return app


app = create_app()
