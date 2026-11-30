import json
import tempfile
import unittest
from pathlib import Path

from eco.core.manifest import AppManifest
from eco.services.catalog_files import CatalogError, load_manifests, validate_manifest_graph

ROOT = Path(__file__).resolve().parents[1]


class CatalogFileTests(unittest.TestCase):
    def test_shipped_catalog_is_valid_and_honest(self):
        manifests = {m.id: m for m in load_manifests(ROOT / "catalog")}
        self.assertEqual(manifests["libreoffice"].availability.value, "external")
        self.assertEqual(manifests["orboffice"].availability.value, "external")
        for app_id in ("aegis", "spes", "flow"):
            self.assertEqual(manifests[app_id].availability.value, "listed_only")
        self.assertTrue(all(not m.verified for m in manifests.values()))

    def test_invalid_file_reports_filename(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "bad.json").write_text(json.dumps({"id": "Bad Id"}))
            with self.assertRaises(CatalogError) as ctx:
                load_manifests(Path(d))
            self.assertIn("bad.json", str(ctx.exception))

    def test_dependency_cycle_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            common = dict(source="orb_official", availability="listed_only",
                          summary="s", publisher="p")
            Path(d, "a.json").write_text(json.dumps(dict(
                id="app-a", name="A", version="1", dependencies=["app-b"], **common)))
            Path(d, "b.json").write_text(json.dumps(dict(
                id="app-b", name="B", version="1", dependencies=["app-a"], **common)))
            with self.assertRaises(CatalogError) as ctx:
                load_manifests(Path(d))
            self.assertIn("dependency cycle", str(ctx.exception))

    def test_iterative_graph_validation_handles_a_deep_chain(self):
        manifests = []
        total = 1200
        for index in range(total):
            dependencies = [f"app-{index + 1:04}"] if index < total - 1 else []
            manifests.append(AppManifest.from_dict(dict(
                id=f"app-{index:04}", name=f"App {index}", version="1",
                source="orb_official", availability="listed_only",
                summary="s", publisher="Orb", dependencies=dependencies,
            )))
        validate_manifest_graph(manifests)

    def test_unknown_dependency_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "a.json").write_text(json.dumps(dict(
                id="aa", name="A", version="1", source="orb_official", availability="listed_only",
                summary="s", publisher="p", dependencies=["ghost"])))
            with self.assertRaises(CatalogError):
                load_manifests(Path(d))


if __name__ == "__main__":
    unittest.main()
