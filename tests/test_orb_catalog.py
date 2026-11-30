from pathlib import Path

from eco.core.manifest import Availability, Source
from eco.services.catalog_files import load_manifests


def test_orboffice_is_a_real_external_catalog_entry():
    catalog = Path(__file__).resolve().parents[1] / "catalog"
    manifests = load_manifests(catalog)
    app = next(manifest for manifest in manifests if manifest.id == "orboffice")

    assert app.name == "OrbOffice"
    assert app.version == "0.2.0"
    assert app.source is Source.ORB_OFFICIAL
    assert app.availability is Availability.EXTERNAL_LAUNCH
    assert app.launch_url == "https://github.com/YunaBugendai/OrbOffice/releases/latest"
    assert app.repository_url == "https://github.com/YunaBugendai/OrbOffice"
    assert "local-first" in app.capabilities
    assert app.permissions == ()
