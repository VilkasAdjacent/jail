from jail import locking


def test_same_inputs_same_fingerprint():
    a = locking.compute_fingerprint("sha256:s", "sha256:sc", "default@1", "m", "{}")
    b = locking.compute_fingerprint("sha256:s", "sha256:sc", "default@1", "m", "{}")
    assert a == b


def test_any_input_change_changes_fingerprint():
    baseline = locking.compute_fingerprint("sha256:s", "sha256:sc", "default@1", "m", "{}")
    changed = [
        locking.compute_fingerprint("sha256:X", "sha256:sc", "default@1", "m", "{}"),
        locking.compute_fingerprint("sha256:s", "sha256:X", "default@1", "m", "{}"),
        locking.compute_fingerprint("sha256:s", "sha256:sc", "strict@1", "m", "{}"),
        locking.compute_fingerprint("sha256:s", "sha256:sc", "default@1", "other-model", "{}"),
    ]
    for c in changed:
        assert c != baseline


def test_canonicalize_strips_comments_and_normalizes_newlines():
    a = locking.canonicalize_source("# comment\r\nport 443\r\n")
    b = locking.canonicalize_source("port 443")
    assert a == b


def test_sha256_format():
    assert locking.sha256("").startswith("sha256:")
    # Known SHA-256 of the empty string.
    assert locking.sha256("") == (
        "sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    )


def test_provider_params_canonical_matches_reference_number_format():
    assert locking.canonical_provider_params(0) == '{"temperature":0}'
    assert locking.canonical_provider_params(0.0) == '{"temperature":0}'
    assert locking.canonical_provider_params(0.4) == '{"temperature":0.4}'
