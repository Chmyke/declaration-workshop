import pytest
from django.http import Http404, HttpResponse
from django.template import Context, Template
from features.models import ModuleSwitch
from features.services import is_enabled, require_module

PHASE_1_MODULES = ["declaration", "amendments", "debate", "committee", "archive"]


def test_unknown_module_is_disabled(db):
    assert is_enabled("never-created") is False


def test_disabled_module_is_not_enabled(db):
    ModuleSwitch.objects.create(name="sleeping", enabled=False)
    assert is_enabled("sleeping") is False


def test_enabled_module_is_enabled(db):
    ModuleSwitch.objects.create(name="awake", enabled=True)
    assert is_enabled("awake") is True


def test_view_returns_404_when_module_is_disabled(db, rf):
    ModuleSwitch.objects.create(name="gated", enabled=False)

    @require_module("gated")
    def view(request):
        return HttpResponse("ok")

    with pytest.raises(Http404):
        view(rf.get("/"))


def test_view_runs_when_module_is_enabled(db, rf):
    ModuleSwitch.objects.create(name="gated", enabled=True)

    @require_module("gated")
    def view(request):
        return HttpResponse("ok")

    response = view(rf.get("/"))
    assert response.status_code == 200
    assert response.content == b"ok"


def test_view_returns_404_when_module_is_absent(db, rf):
    @require_module("missing")
    def view(request):
        return HttpResponse("ok")

    with pytest.raises(Http404):
        view(rf.get("/"))


def render_gate(module):
    template = Template(
        '{% load features %}{% if_module "' + module + '" %}shown{% endif_module %}'
    )
    return template.render(Context({}))


def test_template_tag_hides_block_when_module_is_disabled(db):
    ModuleSwitch.objects.create(name="hidden", enabled=False)
    assert render_gate("hidden") == ""


def test_template_tag_hides_block_when_module_is_absent(db):
    assert render_gate("missing") == ""


def test_template_tag_shows_block_when_module_is_enabled(db):
    ModuleSwitch.objects.create(name="visible", enabled=True)
    assert render_gate("visible") == "shown"


@pytest.mark.parametrize("name", PHASE_1_MODULES)
def test_phase_1_modules_are_enabled_after_migration(db, name):
    assert is_enabled(name) is True
