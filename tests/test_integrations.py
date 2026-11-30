import pytest

from eco.integrations import registry


@pytest.fixture(autouse=True)
def reset_registry():
    registry.clear()
    yield
    registry.clear()


class Adapter:
    def __init__(self, app_id="demo-app"):
        self.app_id = app_id

    def on_install(self, user_id): pass
    def on_uninstall(self, user_id): pass
    def launch_route(self, user_id): return "/demo"
    def health(self): return True, "ok"


def test_register_accepts_a_valid_adapter():
    adapter = Adapter()
    registry.register(adapter)
    assert registry.get("demo-app") is adapter
    assert registry.all_adapters() == [adapter]


def test_register_rejects_invalid_application_ids():
    for app_id in ("Demo App", "../demo", "", "A"):
        with pytest.raises(ValueError):
            registry.register(Adapter(app_id))


def test_register_rejects_silent_adapter_replacement():
    registry.register(Adapter())
    with pytest.raises(ValueError, match="already registered"):
        registry.register(Adapter())
    assert registry.get("demo-app") is not None


def test_register_same_adapter_instance_is_idempotent():
    adapter = Adapter()
    registry.register(adapter)
    registry.register(adapter)
    assert registry.all_adapters() == [adapter]


def test_register_rejects_objects_that_do_not_implement_the_protocol():
    with pytest.raises(TypeError):
        registry.register(object())
