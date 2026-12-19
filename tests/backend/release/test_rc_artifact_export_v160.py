"""Synthetic transport fixtures only: no actual RC/model/install/publication."""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import urllib.request
import zipfile

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("rc_export_under_test", ROOT / "scripts/export-accepted-rc.py")
assert spec and spec.loader
exporter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exporter)
COMMIT = "a" * 40


@pytest.fixture(name="tmp_path")
def artifact_test_root(tmp_path_factory):
    # Receipt tests extract an entire candidate below a second evidence tree.
    # Omit the test name from the temporary path to fit legacy Windows limits.
    # Keep the complete archive paths and a fresh directory for every case.
    return tmp_path_factory.mktemp("n")


def put(root, name, content):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return {"path": name, "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()}


def transport_fixture(root):
    """Never a genuine accepted bundle; only exercise byte transport mechanics."""
    files = {}
    for name in exporter.REQUIRED_FILES:
        content = b'{"synthetic_fixture":true}' if name.endswith(".json") else b"synthetic transport only"
        files[name] = put(root, name, content)
    for kind, suffix in (("nsis", "-setup.exe"), ("msi", ".msi")):
        current = put(root, f"desktop/src-tauri/target/release/bundle/{kind}/synthetic16{suffix}", b"synthetic current " + kind.encode())
        previous = put(root, f"build/upgrade-baseline/synthetic8{suffix}", b"synthetic previous " + kind.encode())
        evidence = {"synthetic_fixture": True, "artifacts": {"candidate": {"name": Path(current["path"]).name, "bytes": current["bytes"], "sha256": current["sha256"]},
                                                             "previous": {"name": Path(previous["path"]).name, "bytes": previous["bytes"], "sha256": previous["sha256"]}}}
        name = f"build/v1601-evidence/{kind}-installer-smoke.json"
        files[name] = put(root, name, json.dumps(evidence).encode())
    return files


def transport_zip(root, output, *, entries=None, extras=(), index_mutation=None):
    entries = entries if entries is not None else exporter.index_from_closure(root, COMMIT)["files"]
    index = {"schema_version": 1, "target_version": "16.0.1", "source_commit": COMMIT,
             "accepted_candidate": True, "files": entries}
    if index_mutation:
        index_mutation(index)
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("artifact-index.json", json.dumps(index))
        for entry in entries:
            archive.write(root / entry["path"], entry["path"])
        for info, content in extras:
            archive.writestr(info, content)
    return output


def test_export_blocked_rc_creates_no_transport(tmp_path, monkeypatch):
    calls = []

    def refused(root):
        calls.append(root)
        raise exporter.TransportError("existing full RC is BLOCKED")

    monkeypatch.setattr(exporter, "verify_actual_rc", refused)
    output = tmp_path / "not-created.zip"
    with pytest.raises(exporter.TransportError):
        exporter.export_archive(tmp_path, output)
    assert calls == [tmp_path]
    assert not output.exists()


def test_current_receiver_rejects_previous_target_even_with_current_paths(tmp_path):
    transport_fixture(tmp_path)
    archive = transport_zip(tmp_path, tmp_path / "previous.zip",
                            index_mutation=lambda index: index.update(target_version="16.0.0"))
    with pytest.raises(exporter.TransportError, match="selected commit"):
        exporter.validate_archive(archive, COMMIT)


@pytest.mark.parametrize("filename", ["RELEASE_STATUS.json", "EVIDENCE_MANIFEST.json", "TEST_MATRIX.json", "MODEL_BENCHMARK.json"])
def test_transport_requires_every_fixed_accepted_release_metadata_snapshot(tmp_path, filename):
    name = "build/v1601-evidence/accepted/release-metadata/" + filename
    assert name in exporter.REQUIRED_FILES
    transport_fixture(tmp_path)
    (tmp_path / name).unlink()
    with pytest.raises((ValueError, OSError)):
        exporter.index_from_closure(tmp_path, COMMIT)


def test_closure_retains_hashed_raw_attachments_and_packages_without_writing(tmp_path):
    transport_fixture(tmp_path)
    evidence = put(tmp_path, "build/v1601-evidence/accepted/synthetic-junit.xml", b'<testsuite name="synthetic"/>')
    put(tmp_path, "build/v1601-evidence/accepted/rc-bundle.json", json.dumps({"synthetic_fixture": True, "raw": {"path": evidence["path"], "sha256": evidence["sha256"]}}).encode())
    index = exporter.index_from_closure(tmp_path, COMMIT)
    assert index["source_commit"] == COMMIT
    assert evidence in index["files"]
    assert len(index["files"]) == len(exporter.REQUIRED_FILES) + 5
    assert not (tmp_path / "artifact-index.json").exists()


def test_original_uppercase_reference_hashes_are_not_rewritten(tmp_path):
    transport_fixture(tmp_path)
    raw = put(tmp_path, "build/v1601-evidence/accepted/synthetic.xml", b"synthetic fixture")
    payload = json.dumps({"synthetic_fixture": True, "raw": {"path": raw["path"], "sha256": raw["sha256"].upper()}}).encode()
    path = tmp_path / "build/v1601-evidence/accepted/rc-bundle.json"
    path.write_bytes(payload)
    index = exporter.index_from_closure(tmp_path, COMMIT)
    assert raw in index["files"]
    assert path.read_bytes() == payload


@pytest.mark.parametrize("name", [
    "README.md", "../outside", "C:/repo/outside", "build\\private", "build/v1601-evidence/accepted/.env",
    "build/v1601-evidence/accepted/runtime.db", "build/v1601-evidence/accepted/conversation-export.json",
    "build/v1601-evidence/accepted/microphone.wav", "build/v1601-evidence/accepted/private/history.json",
    "build/v1601-evidence/accepted/CON.txt", "build/v1601-evidence/accepted/file:stream",
    "build/v1601-evidence/accepted/file. ", "build/v1601-evidence/accepted/private.zip",
])
def test_private_or_unsafe_paths_are_rejected(name):
    with pytest.raises(ValueError):
        exporter.public_path(name)


@pytest.mark.parametrize("content", [
    b"SQLite format 3\x00data", b'{"argv":"C:/repo/raw/report.json"}',
    b'{"argv":"/home/private-machine/raw"}', b'{"api_key":"private-value"}',
    b'{"endpoint":"https://account:password@example.invalid"}',
    b'{"email":"real.person@example.invalid"}', b"-----BEGIN " + b"PRIVATE" + b" KEY-----secret",
])
def test_private_raw_evidence_fails_without_redacting_bytes(tmp_path, content):
    transport_fixture(tmp_path)
    path = tmp_path / "build/v1601-evidence/accepted/default-model-identity.json"
    path.write_bytes(content)
    with pytest.raises(ValueError):
        exporter.index_from_closure(tmp_path, COMMIT)
    assert path.read_bytes() == content


def test_sqlite_library_marker_is_not_misidentified_as_a_user_database():
    exporter.public_content("desktop/src-tauri/target/release/_internal/sqlite3.dll", b"MZ synthetic library constant SQLite format 3\x00")


def certifi_public_ca():
    import certifi

    block = Path(certifi.where()).read_bytes()
    assert len(block) == 234354
    assert hashlib.sha256(block).hexdigest() == "bbc7e9c01d7551bb8a159b5dedd989b8ee3ce105aff522b68eb1b01bf854cab0"
    return block


@pytest.mark.parametrize("prefix", ["desktop/src-tauri/target/release", "build/v1601-evidence/accepted/frozen-candidate"])
def test_locked_public_certifi_ca_can_roundtrip_without_permitting_private_pem(tmp_path, prefix):
    transport_fixture(tmp_path)
    name = prefix + "/_internal/certifi/cacert.pem"
    asset = put(tmp_path, name, certifi_public_ca())
    assert exporter.public_path(name) == name
    put(tmp_path, "build/v1601-evidence/accepted/rc-bundle.json", json.dumps({"synthetic_fixture": True, "ca": {
        "path": name, "sha256": asset["sha256"]}}).encode())
    assert asset in exporter.index_from_closure(tmp_path, COMMIT)["files"]
    archive = transport_zip(tmp_path, tmp_path / "public-ca.zip")
    received = tmp_path / "build/v1601-evidence/received-public-ca"
    exporter.receive_archive(tmp_path, archive, received, COMMIT)
    assert (received / name).read_bytes() == certifi_public_ca()


@pytest.mark.parametrize("content", [b"", b"not a public CA", b"-----BEGIN " + b"PRIVATE KEY-----secret"])
def test_certifi_name_does_not_authorize_changed_or_empty_bytes_even_with_matching_index(tmp_path, content):
    transport_fixture(tmp_path)
    asset = put(tmp_path, "desktop/src-tauri/target/release/_internal/certifi/cacert.pem", content)
    entries = exporter.index_from_closure(tmp_path, COMMIT)["files"]
    entries.append(asset)
    archive = transport_zip(tmp_path, tmp_path / "untrusted-ca.zip", entries=entries)
    with pytest.raises(ValueError):
        exporter.validate_archive(archive, COMMIT)
    importer = exporter.module("import-accepted-rc")
    expanded = tmp_path / "build/v1601-evidence/raw-import"
    with zipfile.ZipFile(archive) as source:
        source.extractall(expanded)
    with pytest.raises(ValueError):
        importer.plan(expanded, tmp_path, COMMIT)


@pytest.mark.parametrize("mutation", ["byte", "truncated", "appended"])
def test_certifi_public_ca_requires_exact_locked_resource_bytes(tmp_path, mutation):
    name = "desktop/src-tauri/target/release/_internal/certifi/cacert.pem"
    block = certifi_public_ca()
    block = bytes([block[0] ^ 1]) + block[1:] if mutation == "byte" else block[:-1] if mutation == "truncated" else block + b"extra"
    put(tmp_path, name, block)
    with pytest.raises(ValueError):
        exporter.checked_hash(tmp_path / name, name, started=exporter.time.monotonic())


@pytest.mark.parametrize("name", [
    "build/v1601-evidence/accepted/cacert.pem", "build/v1601-evidence/accepted/_internal/certifi/other.pem",
    "build/v1601-evidence/accepted/_internal/Certifi/cacert.pem", "build/v1601-evidence/accepted/_internal/certifi/cacert.PEM",
    "siyi/_internal/certifi/cacert.pem", "build/v1601-evidence/accepted/private/_internal/certifi/cacert.pem",
])
def test_certifi_resource_exception_is_exact_and_does_not_expand_allowed_roots(name):
    with pytest.raises(ValueError):
        exporter.public_path(name)


@pytest.fixture
def synthetic_ssl_companion(monkeypatch):
    importer = exporter.module("import-accepted-rc")
    content = b"Synthetic public OpenSSL distrust certificate fixture.\n"
    registry = dict(importer.PUBLIC_TLS_RESOURCES)
    registry["/_internal/codex-rejected-cas.pem"] = (len(content), hashlib.sha256(content).hexdigest())
    monkeypatch.setattr(importer, "PUBLIC_TLS_RESOURCES", registry)
    return content


@pytest.mark.parametrize("prefix", ["desktop/src-tauri/target/release", "build/v1601-evidence/accepted/frozen-candidate"])
def test_exact_public_ssl_companion_can_roundtrip_without_other_pem_permissions(tmp_path, prefix, synthetic_ssl_companion):
    transport_fixture(tmp_path)
    name = prefix + "/_internal/codex-rejected-cas.pem"
    asset = put(tmp_path, name, synthetic_ssl_companion)
    assert exporter.public_path(name) == name
    put(tmp_path, "build/v1601-evidence/accepted/rc-bundle.json", json.dumps({"synthetic_fixture": True, "ca": asset}).encode())
    assert asset in exporter.index_from_closure(tmp_path, COMMIT)["files"]
    archive = transport_zip(tmp_path, tmp_path / "synthetic-public-ssl.zip")
    received = tmp_path / "build/v1601-evidence/received-public-ssl"
    exporter.receive_archive(tmp_path, archive, received, COMMIT)
    assert (received / name).read_bytes() == synthetic_ssl_companion


@pytest.mark.parametrize("content", [b"", b"replacement", b"-----BEGIN " + b"PRIVATE KEY-----secret"])
def test_ssl_companion_name_never_authorizes_changed_or_private_bytes(tmp_path, content):
    name = "desktop/src-tauri/target/release/_internal/codex-rejected-cas.pem"
    put(tmp_path, name, content)
    with pytest.raises(ValueError):
        exporter.checked_hash(tmp_path / name, name, started=exporter.time.monotonic())


NOTICE_SUFFIX = "/_internal/numpy-2.5.1.dist-info/licenses/numpy/_core/include/numpy/libdivide/LICENSE.txt"


@pytest.fixture
def synthetic_public_notice(monkeypatch):
    """Only synthetic bytes are trusted by this test's temporary registry."""
    importer = exporter.module("import-accepted-rc")
    block = b"Synthetic public notice; author@example.invalid\nPermission notice.\n"
    registry = dict(importer.PUBLIC_NOTICE_RESOURCES)
    registry[NOTICE_SUFFIX] = (len(block), hashlib.sha256(block).hexdigest())
    monkeypatch.setattr(importer, "PUBLIC_NOTICE_RESOURCES", registry)
    return block


@pytest.mark.parametrize("prefix", ["desktop/src-tauri/target/release", "build/v1601-evidence/accepted/synthetic-candidate"])
def test_exact_notice_roundtrips_only_after_full_byte_validation(tmp_path, prefix, synthetic_public_notice):
    transport_fixture(tmp_path)
    name = prefix + NOTICE_SUFFIX
    asset = put(tmp_path, name, synthetic_public_notice)
    # Generic callers never receive an email waiver, even at a known path.
    with pytest.raises(ValueError):
        exporter.public_content(name, synthetic_public_notice)
    assert exporter.checked_hash(tmp_path / name, name, started=exporter.time.monotonic()) == (asset["bytes"], asset["sha256"])
    put(tmp_path, "build/v1601-evidence/accepted/rc-bundle.json",
        json.dumps({"synthetic_fixture": True, "notice": asset}).encode())
    archive = transport_zip(tmp_path, tmp_path / "synthetic-notice.zip")
    received = tmp_path / "build/v1601-evidence/in"
    exporter.receive_archive(tmp_path, archive, received, COMMIT)
    assert (received / name).read_bytes() == synthetic_public_notice


@pytest.mark.parametrize("mutation", ["replace", "append", "truncate", "empty"])
def test_self_consistent_changed_notice_is_rejected_by_file_zip_and_import(tmp_path, synthetic_public_notice, mutation):
    transport_fixture(tmp_path)
    name = "build/v1601-evidence/accepted/synthetic-candidate" + NOTICE_SUFFIX
    block = (b"X" + synthetic_public_notice[1:] if mutation == "replace" else
             synthetic_public_notice + b"extra" if mutation == "append" else
             synthetic_public_notice[:-1] if mutation == "truncate" else b"")
    asset = put(tmp_path, name, block)
    with pytest.raises(ValueError):
        exporter.checked_hash(tmp_path / name, name, started=exporter.time.monotonic())
    entries = exporter.index_from_closure(tmp_path, COMMIT)["files"] + [asset]
    archive = transport_zip(tmp_path, tmp_path / "changed-notice.zip", entries=entries)
    with pytest.raises(ValueError):
        exporter.validate_archive(archive, COMMIT)
    expanded = tmp_path / "build/v1601-evidence/in"
    with zipfile.ZipFile(archive) as source:
        source.extractall(expanded)  # All entries are this test's fixed safe paths.
    with pytest.raises(ValueError):
        exporter.module("import-accepted-rc").plan(expanded, tmp_path, COMMIT)


@pytest.mark.parametrize("content", [
    b"-----BEGIN " + b"PRIVATE KEY-----synthetic", b"sk-" + b"notice_synthetic_0000000000000000",
    b"C" + b":/" + b"Users/synthetic-notice/file", b"D" + b":/" + b"synthetic-notice/file",
    b"130" + b"00000000", b"000000000" + b"000000000", b"/home/" + b"synthetic-notice/file",
    b'{"api_key":"synthetic-notice-value"}', b"https://account" + b":password@example.invalid",
    b"SQLite format 3\x00synthetic-notice",
])
def test_verified_notice_skips_only_email_not_secrets_other_pii_or_databases(tmp_path, monkeypatch, content):
    importer = exporter.module("import-accepted-rc")
    registry = dict(importer.PUBLIC_NOTICE_RESOURCES)
    registry[NOTICE_SUFFIX] = (len(content), hashlib.sha256(content).hexdigest())
    monkeypatch.setattr(importer, "PUBLIC_NOTICE_RESOURCES", registry)
    name = "build/v1601-evidence/accepted/synthetic-candidate" + NOTICE_SUFFIX
    put(tmp_path, name, content)
    with pytest.raises(ValueError):
        exporter.checked_hash(tmp_path / name, name, started=exporter.time.monotonic())


@pytest.mark.parametrize("suffix", [NOTICE_SUFFIX.replace("LICENSE.txt", "license.txt"),
                                  NOTICE_SUFFIX.replace("numpy-2.5.1", "NUMPY-2.5.1"),
                                  NOTICE_SUFFIX.replace("/_internal/", "/_INTERNAL/")])
def test_known_notice_case_alias_is_never_a_trust_boundary(suffix):
    with pytest.raises(ValueError):
        exporter.public_path("build/v1601-evidence/accepted/synthetic-candidate" + suffix)


@pytest.mark.parametrize("name", [
    "build/v1601-evidence/accepted/LICENSE.txt", "build/v1601-evidence/accepted/third-party/LICENSE.md",
    "build/v1601-evidence/accepted/synthetic-candidate" + NOTICE_SUFFIX.replace("numpy-2.5.1", "numpy-2.5.2"),
])
def test_unknown_license_emails_remain_private(tmp_path, name):
    put(tmp_path, name, b"Synthetic notice author@example.invalid")
    with pytest.raises(ValueError):
        exporter.checked_hash(tmp_path / name, name, started=exporter.time.monotonic())


def test_verified_notice_is_read_with_its_exact_bound(tmp_path, monkeypatch, synthetic_public_notice):
    name = "build/v1601-evidence/accepted/synthetic-candidate" + NOTICE_SUFFIX
    put(tmp_path, name, synthetic_public_notice)
    target = tmp_path / name
    actual_open = Path.open
    reads = []

    class Bounded(io.BytesIO):
        def read(self, size=-1):
            reads.append(size)
            assert size == len(synthetic_public_notice) + 1
            return super().read(size)

    def opened(path, *args, **kwargs):
        return Bounded(synthetic_public_notice) if path == target else actual_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", opened)
    exporter.checked_hash(target, name, started=exporter.time.monotonic())
    assert reads == [len(synthetic_public_notice) + 1]


def test_notice_email_policy_is_unreachable_until_complete_hash_matches(tmp_path, monkeypatch, synthetic_public_notice):
    name = "build/v1601-evidence/accepted/synthetic-candidate" + NOTICE_SUFFIX
    put(tmp_path, name, b"X" + synthetic_public_notice[1:])
    calls = []
    monkeypatch.setattr(exporter, "_scan_public_content", lambda *args, **kwargs: calls.append(True))
    with pytest.raises(ValueError):
        exporter.checked_hash(tmp_path / name, name, started=exporter.time.monotonic())
    assert calls == []


def test_oversized_notice_is_rejected_before_opening_content(tmp_path, monkeypatch, synthetic_public_notice):
    name = "build/v1601-evidence/accepted/synthetic-candidate" + NOTICE_SUFFIX
    put(tmp_path, name, synthetic_public_notice + b"extra")
    monkeypatch.setattr(Path, "open", lambda *args, **kwargs: pytest.fail("oversized notice must not be read"))
    with pytest.raises(ValueError):
        exporter.checked_hash(tmp_path / name, name, started=exporter.time.monotonic())


def test_unknown_notice_cannot_call_the_verified_email_reader():
    with pytest.raises(ValueError):
        exporter._public_notice_content("build/v1601-evidence/accepted/unknown/LICENSE.txt", b"author@example.invalid")


@pytest.mark.parametrize("mutation", ["missing", "hash", "case_alias", "duplicate_key"])
def test_invalid_reference_closure_fails(tmp_path, mutation):
    transport_fixture(tmp_path)
    one = put(tmp_path, "build/v1601-evidence/accepted/raw.xml", b"synthetic")
    if mutation == "missing":
        (tmp_path / one["path"]).unlink()
    elif mutation == "hash":
        one["sha256"] = "0" * 64
    value = {"synthetic_fixture": True, "raw": one}
    if mutation == "case_alias":
        two = dict(one, path=one["path"].replace("raw.xml", "RAW.xml"))
        value["duplicate"] = two
    payload = json.dumps(value).encode()
    if mutation == "duplicate_key":
        payload = b'{"synthetic_fixture":true,"synthetic_fixture":false}'
    put(tmp_path, "build/v1601-evidence/accepted/rc-bundle.json", payload)
    with pytest.raises((ValueError, OSError)):
        exporter.index_from_closure(tmp_path, COMMIT)


def test_zip_receive_is_fresh_bounded_and_does_not_materialize_candidate(tmp_path):
    transport_fixture(tmp_path)
    archive = transport_zip(tmp_path, tmp_path / "synthetic.zip")
    received = tmp_path / "build/v1601-evidence/fresh-input"
    result = exporter.receive_archive(tmp_path, archive, received, COMMIT)
    assert result["status"] == "TRANSPORT_VALIDATED_NOT_RC_ACCEPTED"
    assert (received / "artifact-index.json").is_file()
    with pytest.raises(ValueError):
        exporter.receive_archive(tmp_path, archive, received, COMMIT)


@pytest.mark.parametrize("mutation", ["extra", "traversal", "case_alias", "symlink", "source", "hash", "private_index", "schema_type", "missing_required"])
def test_unsafe_zip_does_not_create_extraction_directory(tmp_path, mutation):
    transport_fixture(tmp_path)
    extras, mutate = [], None
    entries = exporter.index_from_closure(tmp_path, COMMIT)["files"]
    if mutation == "extra":
        extras = [("build/v1601-evidence/accepted/unindexed.json", b"{}")]
    elif mutation == "traversal":
        extras = [("../escaped.json", b"{}")]
    elif mutation == "case_alias":
        extras = [(entries[0]["path"].upper(), b"alias")]
    elif mutation == "symlink":
        info = zipfile.ZipInfo("build/v1601-evidence/accepted/linked.json")
        info.create_system = 3
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        extras = [(info, b"../outside")]
    elif mutation == "source":
        mutate = lambda index: index.update(source_commit="b" * 40)
    elif mutation == "hash":
        entries[0]["sha256"] = "0" * 64
    elif mutation == "private_index":
        mutate = lambda index: index.update(private_machine="secret")
    elif mutation == "schema_type":
        mutate = lambda index: index.update(schema_version=True)
    else:
        entries = [entry for entry in entries if entry["path"] != "build/generated/build-info.json"]
    archive = transport_zip(tmp_path, tmp_path / "unsafe.zip", entries=entries, extras=extras, index_mutation=mutate)
    target = tmp_path / "build/v1601-evidence/never-created"
    with pytest.raises((ValueError, OSError)):
        exporter.receive_archive(tmp_path, archive, target, COMMIT)
    assert not target.exists()


def test_receive_dotdot_destination_cannot_escape_generated_root(tmp_path):
    transport_fixture(tmp_path)
    archive = transport_zip(tmp_path, tmp_path / "synthetic.zip")
    with pytest.raises(ValueError):
        exporter.receive_archive(tmp_path, archive, tmp_path / "build/v1601-evidence/../../outside", COMMIT)


@pytest.mark.parametrize("mutation", ["unindexed", "changed", "index_metadata", "schema_type", "required_removed"])
def test_expanded_transport_is_rechecked_before_upload(tmp_path, mutation):
    transport_fixture(tmp_path)
    archive = transport_zip(tmp_path, tmp_path / "synthetic.zip")
    directory = tmp_path / "build/v1601-evidence/fresh-input"
    exporter.receive_archive(tmp_path, archive, directory, COMMIT)
    if mutation == "unindexed":
        put(directory, "build/v1601-evidence/accepted/private-audio.wav", b"synthetic")
    elif mutation == "changed":
        put(directory, "build/v1601-evidence/accepted/default-model-identity.json", b"changed")
    else:
        path = directory / "artifact-index.json"
        index = json.loads(path.read_text())
        if mutation == "schema_type":
            index["schema_version"] = True
        elif mutation == "required_removed":
            name = "build/generated/build-info.json"
            index["files"] = [entry for entry in index["files"] if entry["path"] != name]
            (directory / name).unlink()
        else:
            index["private_metadata"] = "not allowed"
        path.write_text(json.dumps(index))
    with pytest.raises(ValueError):
        exporter.validate_directory(tmp_path, directory, COMMIT)


def test_hardlinked_attachment_is_not_exportable(tmp_path):
    transport_fixture(tmp_path)
    path = tmp_path / "build/v1601-evidence/accepted/default-model-identity.json"
    os.link(path, tmp_path / "synthetic-hardlink.json")
    with pytest.raises(ValueError):
        exporter.index_from_closure(tmp_path, COMMIT)


@pytest.mark.parametrize("limit", ["files", "bytes", "index"])
def test_transport_bounds_fail_before_extraction(tmp_path, monkeypatch, limit):
    transport_fixture(tmp_path)
    archive = transport_zip(tmp_path, tmp_path / "synthetic.zip")
    monkeypatch.setattr(exporter, {"files": "MAX_FILES", "bytes": "MAX_BYTES", "index": "MAX_INDEX_BYTES"}[limit], 1)
    with pytest.raises(ValueError):
        exporter.receive_archive(tmp_path, archive, tmp_path / "build/v1601-evidence/over-limit", COMMIT)
    assert not (tmp_path / "build/v1601-evidence/over-limit").exists()


def test_nested_frozen_library_cannot_hide_database(tmp_path):
    transport_fixture(tmp_path)
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as library:
        library.writestr("synthetic.pyc", b"SQLite format 3\x00not-code")
    attachment = put(tmp_path, "desktop/src-tauri/target/release/_internal/base_library.zip", data.getvalue())
    index = exporter.index_from_closure(tmp_path, COMMIT)
    index["files"].append(attachment)
    archive = transport_zip(tmp_path, tmp_path / "synthetic-library.zip", entries=index["files"])
    with pytest.raises(ValueError):
        exporter.validate_archive(archive, COMMIT)


def test_actual_rc_verification_invokes_original_ten_gate_consumer_and_fails_closed(tmp_path, monkeypatch):
    transport_fixture(tmp_path)
    calls = []

    class Builder:
        def _release_source_identity(self, root):
            calls.append("source")
            return {"source_commit": COMMIT, "source_version": "16.0.1", "workspace_clean": True}

        def generate_manifest(self, root, build_type):
            calls.append("manifest")
            assert build_type == "Release"
            return {"synthetic_fixture": True}

    class Gate:
        def check_bundle(self, root, bundle, **kwargs):
            calls.append("original-full-rc")
            assert bundle == {"synthetic_fixture": True}
            return {"status": "BLOCKED", "passed": False}

    real_module = exporter.module
    monkeypatch.setattr(exporter, "module", lambda name: Builder() if name == "generate_build_info" else Gate() if name == "rc_gate" else real_module(name))
    with pytest.raises(ValueError):
        exporter.verify_actual_rc(tmp_path)
    assert calls == ["source", "manifest", "original-full-rc"]


def test_redirect_never_forwards_github_authorization():
    handler = exporter.AssetRedirects()
    request = urllib.request.Request("https://api.github.com/repos/Owner/Repo/releases/assets/1", headers={"Authorization": "Bearer synthetic", "Cookie": "synthetic=1"})
    redirected = handler.redirect_request(request, None, 302, "Found", {}, "https://release-assets.githubusercontent.com/synthetic")
    assert redirected is not None
    assert not redirected.has_header("Authorization")
    assert not redirected.has_header("Cookie")
    for url in ["http://release-assets.githubusercontent.com/file", "https://attacker.invalid/file", "https://release-assets.githubusercontent.com:444/file", "https://account@release-assets.githubusercontent.com/file"]:
        with pytest.raises(ValueError):
            handler.redirect_request(request, None, 302, "Found", {}, url)


def test_own_repository_asset_download_is_digest_bound_and_mocked(tmp_path, monkeypatch):
    data = b"synthetic transport bytes, not a real RC"
    digest = hashlib.sha256(data).hexdigest()
    api = "https://api.github.com/repos/Owner/Repo/releases/assets/1"
    metadata = {"id": 1, "url": api, "state": "uploaded", "size": len(data), "name": "synthetic.zip",
                "browser_download_url": "https://github.com/Owner/Repo/releases/download/synthetic/synthetic.zip", "digest": "sha256:" + digest}
    calls = []

    class Response(io.BytesIO):
        def geturl(self):
            return api

    class Opener:
        def open(self, request, timeout):
            calls.append((request.full_url, request.get_header("Accept")))
            return Response(json.dumps(metadata).encode() if len(calls) == 1 else data)

    monkeypatch.setenv("GH_TOKEN", "synthetic-token")
    handlers = []
    def opener(*values):
        handlers.extend(values)
        return Opener()
    monkeypatch.setattr(exporter.urllib.request, "build_opener", opener)
    output = tmp_path / "download.zip"
    result = exporter.download_asset("Owner/Repo", 1, digest, output)
    assert result["status"] == "DOWNLOADED_NOT_ACCEPTED"
    assert output.read_bytes() == data
    assert calls == [(api, "application/vnd.github+json"), (api, "application/octet-stream")]
    assert any(isinstance(handler, urllib.request.ProxyHandler) and handler.proxies == {} for handler in handlers)
    metadata["browser_download_url"] = "https://github.com/Other/Repo/releases/download/synthetic/synthetic.zip"
    calls.clear()
    with pytest.raises(ValueError):
        exporter.download_asset("Owner/Repo", 1, digest, tmp_path / "blocked.zip")
    assert not (tmp_path / "blocked.zip").exists()


def test_workflow_preserves_original_consumers_and_uploads_only_after_success():
    workflow = yaml.safe_load((ROOT / ".github/workflows/rc-acceptance.yml").read_text(encoding="utf-8"))
    job = workflow["jobs"]["accept"]
    assert "refs/heads/main" in job["if"]
    assert job["runs-on"] == "windows-latest"
    steps = job["steps"]
    upload = next(item for item in steps if item.get("uses", "").startswith("actions/upload-artifact@"))
    assert upload["if"] == "${{ success() }}"
    assert upload["with"]["name"] == "Siyi-RC-Acceptance-v16.0.1"
    assert upload["with"]["path"] == "build/v1601-evidence/rc-input/"
    runs = "\n".join(item.get("run", "") for item in steps)
    for command in ["scripts/import-accepted-rc.py", "scripts/check-release-evidence.py", "scripts/rc_gate.py", "scripts/privacy_scan.py --tracked --history"]:
        assert command in runs
    assert runs.index("scripts/import-accepted-rc.py") < runs.index("scripts/rc_gate.py")
    assert "--sha256 $env:INPUT_ASSET_SHA256" in runs
    assert "--commit $env:GITHUB_SHA" in runs
    assert "pip install -r siyi/requirements.lock" in runs
    assert "build-desktop" not in runs and "gh release create" not in runs


def test_actions_zip_is_downloaded_once_with_exact_digest_and_size(tmp_path, monkeypatch):
    data = b"synthetic artifact ZIP bytes, never an accepted RC"
    digest = hashlib.sha256(data).hexdigest()
    calls = []

    class Opener:
        def open(self, request, timeout):
            calls.append(request.full_url)
            return io.BytesIO(data)

    monkeypatch.setenv("GH_TOKEN", "synthetic-token")
    monkeypatch.setattr(exporter.urllib.request, "build_opener", lambda *args: Opener())
    output = tmp_path / "selected.zip"
    result = exporter.download_action_artifact("Owner/Repo", 123, digest, len(data), output)
    assert calls == ["https://api.github.com/repos/Owner/Repo/actions/artifacts/123/zip"]
    assert output.read_bytes() == data
    assert result["status"] == "DOWNLOADED_NOT_ACCEPTED"
    for name, expected_digest, size in [("wrong-hash.zip", "a" * 64, len(data)),
                                        ("oversize.zip", digest, len(data) - 1),
                                        ("short.zip", digest, len(data) + 1)]:
        with pytest.raises(ValueError):
            exporter.download_action_artifact("Owner/Repo", 123, expected_digest, size, tmp_path / name)
    assert not (tmp_path / "rc-input").exists()


def test_actions_redirect_is_fixed_and_strips_credentials_without_widening_release_assets():
    request = urllib.request.Request("https://api.github.com/repos/Owner/Repo/actions/artifacts/123/zip",
                                     headers={"Authorization": "Bearer synthetic", "Cookie": "synthetic=1"})
    url = "https://productionresultssa0.blob.core.windows.net/actions-results/synthetic"
    redirected = exporter.ActionArtifactRedirects().redirect_request(request, None, 302, "Found", {}, url)
    assert redirected is not None and not redirected.has_header("Authorization") and not redirected.has_header("Cookie")
    with pytest.raises(ValueError):
        exporter.AssetRedirects().redirect_request(request, None, 302, "Found", {}, url)
    for bad in ["http://productionresultssa0.blob.core.windows.net/x", "https://attacker.blob.core.windows.net/x",
                "https://productionresultssa0.blob.core.windows.net.attacker.invalid/x",
                "https://account@productionresultssa0.blob.core.windows.net/x",
                "https://productionresultssa0.blob.core.windows.net:444/x"]:
        with pytest.raises(ValueError):
            exporter.ActionArtifactRedirects().redirect_request(request, None, 302, "Found", {}, bad)


@pytest.mark.parametrize("attack", ["traversal", "symlink", "case_duplicate", "count", "bytes"])
def test_digest_valid_actions_zip_still_requires_original_safe_receiver(tmp_path, monkeypatch, attack):
    transport_fixture(tmp_path)
    extras = []
    if attack == "traversal":
        extras.append(("../escape.json", b"synthetic"))
    elif attack == "symlink":
        link = zipfile.ZipInfo("build/v1601-evidence/accepted/synthetic-link.json")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        extras.append((link, b"outside"))
    elif attack == "case_duplicate":
        extras.append(("ARTIFACT-INDEX.JSON", b"{}"))
    archive = transport_zip(tmp_path, tmp_path / "untrusted.zip", extras=extras)
    data = archive.read_bytes()

    class Opener:
        def open(self, request, timeout):
            return io.BytesIO(data)

    monkeypatch.setenv("GH_TOKEN", "synthetic-token")
    monkeypatch.setattr(exporter.urllib.request, "build_opener", lambda *args: Opener())
    downloaded = tmp_path / "received.zip"
    exporter.download_action_artifact("Owner/Repo", 123, hashlib.sha256(data).hexdigest(), len(data), downloaded)
    if attack in {"count", "bytes"}:
        monkeypatch.setattr(exporter, "MAX_FILES" if attack == "count" else "MAX_BYTES", 1)
    directory = tmp_path / "build/v1601-evidence/rc-input"
    with pytest.raises(ValueError):
        exporter.receive_archive(tmp_path, downloaded, directory, COMMIT)
    assert not directory.exists() and not (tmp_path / "escape.json").exists()
