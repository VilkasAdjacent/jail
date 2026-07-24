import os

import pytest
from fakes import FakeChatProvider, LogLevel, ServerConfig

from jail import CachePolicy, JailBuildError, JailCompiler, JailOptions

PROSE = "checkout-api on 443, info logging, 200 connections, gzip on, eu-west-1."
CANNED = (
    '{"service_name":"checkout-api","port":443,"log_level":"Info",'
    '"max_connections":200,"gzip_enabled":true}'
)


def write_source(tmp_path) -> str:
    path = os.path.join(tmp_path, "server.jail")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(PROSE)
    return path


def test_miss_generates_and_writes_lock(tmp_path):
    source = write_source(tmp_path)
    fake = FakeChatProvider(CANNED)
    result = JailCompiler(JailOptions(provider=fake)).build(ServerConfig, source)

    assert result.cache_hit is False
    assert fake.calls == 1
    assert result.value.port == 443
    assert result.value.log_level is LogLevel.Info
    assert os.path.exists(source + ".lock")


def test_hit_spends_no_calls(tmp_path):
    source = write_source(tmp_path)
    fake = FakeChatProvider(CANNED)
    options = JailOptions(provider=fake)

    JailCompiler(options).build(ServerConfig, source)  # miss → writes lock
    second = JailCompiler(options).build(ServerConfig, source)  # hit

    assert second.cache_hit is True
    assert fake.calls == 1
    assert second.tokens_used == 0


def test_drift_regenerates(tmp_path):
    source = write_source(tmp_path)
    fake = FakeChatProvider(CANNED)
    options = JailOptions(provider=fake)

    JailCompiler(options).build(ServerConfig, source)
    with open(source, "w", encoding="utf-8") as fh:
        fh.write(PROSE + " Also disable gzip.")  # change the prose → drift

    again = JailCompiler(options).build(ServerConfig, source)
    assert again.cache_hit is False
    assert fake.calls == 2


def test_frozen_throws_on_missing_lock(tmp_path):
    source = write_source(tmp_path)
    options = JailOptions(provider=FakeChatProvider(CANNED), cache_policy=CachePolicy.FROZEN)
    with pytest.raises(JailBuildError):
        JailCompiler(options).build(ServerConfig, source)


def test_frozen_uses_matching_lock_without_calling_model(tmp_path):
    source = write_source(tmp_path)
    JailCompiler(JailOptions(provider=FakeChatProvider(CANNED))).build(ServerConfig, source)

    cold = FakeChatProvider(CANNED)
    result = JailCompiler(
        JailOptions(provider=cold, cache_policy=CachePolicy.FROZEN)
    ).build(ServerConfig, source)

    assert result.cache_hit is True
    assert cold.calls == 0


def test_regenerate_ignores_matching_lock(tmp_path):
    source = write_source(tmp_path)
    fake = FakeChatProvider(CANNED)
    JailCompiler(JailOptions(provider=fake)).build(ServerConfig, source)
    again = JailCompiler(
        JailOptions(provider=fake, cache_policy=CachePolicy.REGENERATE)
    ).build(ServerConfig, source)

    assert again.cache_hit is False
    assert fake.calls == 2


def test_invalid_json_retries_then_fails(tmp_path):
    source = write_source(tmp_path)
    fake = FakeChatProvider("not json at all")
    with pytest.raises(JailBuildError):
        JailCompiler(JailOptions(provider=fake, max_attempts=2)).build(ServerConfig, source)
    assert fake.calls == 2


def test_lockfile_round_trips(tmp_path):
    source = write_source(tmp_path)
    result = JailCompiler(JailOptions(provider=FakeChatProvider(CANNED))).build(ServerConfig, source)
    from jail.locking import JailLock

    with open(source + ".lock", "r", encoding="utf-8") as fh:
        reloaded = JailLock.deserialize(fh.read())
    assert reloaded.fingerprint == result.lock.fingerprint
    assert reloaded.output["port"] == 443
    assert reloaded.inputs.template_id == "default@1"
