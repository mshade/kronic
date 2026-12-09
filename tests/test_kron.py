import os
import sys
import pytest

from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))


import config

config.TEST = True

import kron
import objects


@pytest.fixture
def cronjob_list():
    return objects.create_cronjob_list()


# Define a fixture to create a timestamp in the past
@pytest.fixture
def past_timestamp():
    return (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()


# Define a fixture to create a timestamp in the future
@pytest.fixture
def future_timestamp():
    return (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()


def test_get_human_readable_time_difference_past(past_timestamp):
    result = kron._get_time_since(past_timestamp)
    assert "d" in result  # Check if the result contains 'd' for days


def test_get_human_readable_time_difference_future(future_timestamp):
    result = kron._get_time_since(future_timestamp)
    assert result == "In the future"  # Check if the result is "In the future"


def test_get_human_readable_time_difference_now():
    result = kron._get_time_since(datetime.now(timezone.utc).isoformat())
    assert result == "0s"  # Check if the result is "0s" for the current time


def test_get_human_readable_time_difference_invalid_format():
    with pytest.raises(ValueError):
        kron._get_time_since("invalid_timestamp")


def test_filter_dict_fields():
    cron_dict_list = [
        {"metadata": {"name": "first", "namespace": "test"}},
        {"metadata": {"name": "second", "namespace": "test"}},
    ]

    assert kron._filter_dict_fields(cron_dict_list) == [
        {"name": "first"},
        {"name": "second"},
    ]

    assert kron._filter_dict_fields(cron_dict_list) == [
        {"name": "first"},
        {"name": "second"},
    ]


def test_clean_api_object(cronjob_list):
    for job in cronjob_list.items:
        assert job.metadata.name == kron._clean_api_object(job)["metadata"]["name"]
        assert (
            job.metadata.namespace
            == kron._clean_api_object(job)["metadata"]["namespace"]
        )
        assert "managedFields" not in kron._clean_api_object(job)["metadata"]


def test_has_label(cronjob_list):
    cronjob = kron._clean_api_object(cronjob_list.items[0])
    assert kron._has_label(cronjob, "app", "test") == True
    assert kron._has_label(cronjob, "app", "badlabel") == False


def test_namespace_filter_denies_access(namespace: str = "test"):
    config.ALLOW_NAMESPACES = "qa"

    @kron.namespace_filter
    def to_be_decorated(namespace, **kwargs):
        # Filter will override this return if behaving properly
        return True

    result = to_be_decorated(namespace)
    assert result is False


def test_namespace_filter_allows_access(namespace: str = "test"):
    config.ALLOW_NAMESPACES = "qa,test"

    @kron.namespace_filter
    def to_be_decorated(namespace, **kwargs):
        # Filter will keep return status if behaving properly
        return True

    result = to_be_decorated(namespace)
    assert result is True


def _trigger(monkeypatch, cronjob):
    """Run trigger_cronjob against a fake API and return the Job it would create"""
    created = {}

    def create_namespaced_job(body, namespace):
        created["job"] = body
        return body

    monkeypatch.setattr(config, "ALLOW_NAMESPACES", "")
    monkeypatch.setattr(
        kron.batch, "read_namespaced_cron_job", lambda name, namespace: cronjob
    )
    monkeypatch.setattr(kron.batch, "create_namespaced_job", create_namespaced_job)

    kron.trigger_cronjob("test", cronjob.metadata.name)
    return created["job"]


def test_trigger_cronjob_keeps_job_template_labels(monkeypatch):
    job = _trigger(monkeypatch, objects.create_cronjob())

    assert job.metadata.labels == {
        "app": "test",
        "kronic.mshade.org/manually-triggered": "true",
        "kronic.mshade.org/created-from": "test",
    }


def test_trigger_cronjob_without_job_template_labels(monkeypatch):
    cronjob = objects.create_cronjob()
    cronjob.spec.job_template.metadata.labels = None

    job = _trigger(monkeypatch, cronjob)

    assert job.metadata.labels == {
        "kronic.mshade.org/manually-triggered": "true",
        "kronic.mshade.org/created-from": "test",
    }
