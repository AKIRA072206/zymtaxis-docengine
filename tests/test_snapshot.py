from copy import deepcopy
import json

from docengine.application.snapshot import SnapshotService, verify_snapshot
from docengine.application.use_cases import CreateDocumentDraftUseCase, IssueDocumentUseCase
from docengine.infrastructure.pdf_adapters import ReportLabPdfAdapter
from docengine.infrastructure.templates import template_definitions

from conftest import make_document_input


def test_snapshot_hash_survives_json_and_detects_tampering(repo, session, issuer, business, deployment):
    document = CreateDocumentDraftUseCase(session, repo).execute(
        make_document_input(issuer, business, deployment)
    )
    document.status = "issued"
    snapshot = SnapshotService.build(
        document, document.issuer, document.business, document.deployment, document.template
    )
    assert verify_snapshot(snapshot)
    restored = json.loads(json.dumps(snapshot))
    assert verify_snapshot(restored)
    restored["payload"]["notes"] = "alterado"
    assert not verify_snapshot(restored)


def test_issued_snapshot_is_not_rewritten_by_template_version_change(
    repo, session, issuer, business, deployment, tmp_path
):
    draft = CreateDocumentDraftUseCase(session, repo).execute(
        make_document_input(issuer, business, deployment)
    )
    issue = IssueDocumentUseCase(session, repo, ReportLabPdfAdapter(), str(tmp_path))
    issued = issue.execute(draft.id)
    frozen = deepcopy(issued.rendered_snapshot_json)
    original_template_id = issued.template_id

    old_template = repo.get_template(original_template_id)
    old_template.is_active = False
    new_definition = next(t for t in template_definitions() if t["code"] == "receipt")
    new_definition["version"] = 2
    new_definition["schema_json"]["sections"].append("nueva_seccion")
    repo.create_template(**new_definition)
    session.commit()

    # Re-issuing is idempotent and cannot mutate the historical snapshot.
    again = issue.execute(draft.id)
    assert again.rendered_snapshot_json == frozen
    assert again.template_id == original_template_id
    assert verify_snapshot(again.rendered_snapshot_json)

    # A new document, on the other hand, selects the new active version.
    new_draft = CreateDocumentDraftUseCase(session, repo).execute(
        make_document_input(issuer, business, deployment)
    )
    assert new_draft.template.version == 2
    assert new_draft.rendered_snapshot_json is None
