"""The editable settings page and the job-site switches."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from jobkit import config as cfgmod

from app import config_form, sites
from app.tests.conftest import post


def current_form() -> dict[str, str]:
    return config_form.form_values(config_form.current())


def read_config(root: Path) -> dict[str, object]:
    data: dict[str, object] = yaml.safe_load((root / "profile" / "config.yaml").read_text(encoding="utf-8"))
    return data


def test_saving_changes_only_the_fields_on_the_page(client: TestClient, demo_root: Path) -> None:
    config = demo_root / "profile" / "config.yaml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            "run:\n  mode: draft\n", "run:\n  mode: draft\n  permission_mode: acceptEdits\n"
        )
        + "dedup:\n  role_similarity: 0.9\n",
        encoding="utf-8",
    )
    form = current_form()
    form["filters.min_score"] = "70"
    form["search.roles"] = "Data Analyst\n\n  Analytics Engineer \n"
    form["search.locations.remote_ok"] = ""  # an unticked box is not sent at all
    response = post(client, "/settings", form)
    assert response.status_code == 303
    saved = read_config(demo_root)
    assert saved["filters"]["min_score"] == 70  # type: ignore[index]
    assert saved["search"]["roles"] == ["Data Analyst", "Analytics Engineer"]  # type: ignore[index]
    assert saved["search"]["locations"]["remote_ok"] is False  # type: ignore[index]
    # Not on the page, so untouched: how Claude runs, and a hand edit.
    assert saved["run"]["permission_mode"] == "acceptEdits"  # type: ignore[index]
    assert saved["dedup"] == {"role_similarity": 0.9}
    assert "Settings saved." in client.get(response.headers["location"]).text


def test_the_page_cannot_set_fields_it_does_not_show(client: TestClient, demo_root: Path) -> None:
    form = current_form()
    form["run.permission_mode"] = "bypassPermissions"
    form["run.mode"] = "draft"
    post(client, "/settings", form)
    saved = read_config(demo_root)
    assert "permission_mode" not in saved["run"]  # type: ignore[operator]


@pytest.mark.parametrize(
    ("name", "value", "message"),
    [
        ("filters.min_score", "lots", "Use a whole number"),
        ("volume.max_drafts_per_run", "-2", "Use a whole number"),
        ("run.time", "noon", "24-hour time"),
        ("writing.gap_policy", "lie", "Pick one of the options"),
    ],
)
def test_bad_values_are_explained_and_nothing_is_saved(
    client: TestClient, demo_root: Path, name: str, value: str, message: str
) -> None:
    before = (demo_root / "profile" / "config.yaml").read_text(encoding="utf-8")
    form = current_form()
    form[name] = value
    response = post(client, "/settings", form)
    assert response.status_code == 400
    assert message in response.text
    assert (demo_root / "profile" / "config.yaml").read_text(encoding="utf-8") == before


def test_a_rule_the_whole_file_breaks_is_shown(client: TestClient) -> None:
    form = current_form()
    form["filters.min_score"] = "500"
    response = post(client, "/settings", form)
    assert response.status_code == 400
    assert "min_score must be between 0 and 100" in response.text


def test_an_unreadable_file_is_backed_up_and_replaced(client: TestClient, demo_root: Path) -> None:
    (demo_root / "profile" / "config.yaml").write_text("version: [1\n", encoding="utf-8")
    page = client.get("/settings")
    assert "could not be read" in page.text
    form = config_form.form_values(cfgmod.defaults())
    form["search.roles"] = "Data Analyst"
    assert post(client, "/settings", form).status_code == 303
    assert read_config(demo_root)["search"]["roles"] == ["Data Analyst"]  # type: ignore[index]
    assert list((demo_root / "runs" / "backups").glob("config-*.yaml"))


SKILL = (
    "---\r\nname: {key}\r\ndescription: test\r\nenabled: {on}  # comment stays\r\n---\r\n\r\n"
    "enabled: true in the body is not the switch\r\n"
)


def test_site_switches_flip_only_the_front_matter_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("JOBKIT_ROOT", str(tmp_path))
    for key, on in (("linkedin-search", "true"), ("getonbrd-search", "false"), ("remotive-search", "false")):
        folder = tmp_path / ".agents" / "skills" / key
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_bytes(SKILL.format(key=key, on=on).encode())
    assert {s.key: s.enabled for s in sites.list_sites()} == {
        "linkedin-search": True,
        "getonbrd-search": False,
    }

    assert sites.set_enabled({"getonbrd-search", "remotive-search"}) == 2
    linkedin = (tmp_path / ".agents" / "skills" / "linkedin-search" / "SKILL.md").read_bytes()
    assert linkedin == SKILL.format(key="linkedin-search", on="false").encode()  # CRLF and comment kept
    remotive = (tmp_path / ".agents" / "skills" / "remotive-search" / "SKILL.md").read_bytes()
    assert b"enabled: false" in remotive  # not offered on the page, so never switched on from it


def test_any_job_site_can_be_added(client: TestClient, demo_root: Path) -> None:
    form = current_form()
    form["search.extra_sites"] = "https://www.Computrabajo.com.ar/empleos/?q=x\n\nbumeran.com.ar\n"
    assert post(client, "/settings", form).status_code == 303
    saved = read_config(demo_root)
    assert saved["search"]["extra_sites"] == ["computrabajo.com.ar/empleos", "bumeran.com.ar"]  # type: ignore[index]
    assert "computrabajo.com.ar/empleos\nbumeran.com.ar</textarea>" in client.get("/settings").text


@pytest.mark.parametrize("bad", ["not a site", "javascript:alert(1)", "localhost", "a.b/../x y"])
def test_something_that_is_not_a_site_is_refused(client: TestClient, bad: str) -> None:
    form = current_form()
    form["search.extra_sites"] = bad
    response = post(client, "/settings", form)
    assert response.status_code == 400
    assert "Write each site like computrabajo.com.ar" in response.text


def test_examples_sit_inside_the_boxes(client: TestClient) -> None:
    text = client.get("/settings").text
    assert 'placeholder="Rosario, Argentina"' in text
    assert "For example:" not in text
