import unittest
from eco.core.manifest import AppManifest, ManifestError, Availability, Source


def valid(**over):
    base = dict(id="libreoffice", name="LibreOffice", version="24.8", source="external",
                availability="external", summary="Office suite.", publisher="The Document Foundation",
                launch_url="https://www.libreoffice.org/", permissions=["files.read"])
    base.update(over)
    return base


class ManifestTests(unittest.TestCase):
    def test_valid_external(self):
        m = AppManifest.from_dict(valid())
        self.assertEqual(m.availability, Availability.EXTERNAL_LAUNCH)
        self.assertEqual(m.source, Source.EXTERNAL)

    def test_unhashable_enum_values_are_manifest_errors(self):
        with self.assertRaises(ManifestError):
            AppManifest.from_dict(valid(source=[]))
        with self.assertRaises(ManifestError):
            AppManifest.from_dict(valid(availability={}))

    def test_all_errors_reported(self):
        with self.assertRaises(ManifestError) as ctx:
            AppManifest.from_dict({"id": "Bad Id", "source": "x"})
        msg = str(ctx.exception)
        self.assertIn("'id' must be a lowercase slug", msg)
        self.assertIn("'source'", msg)
        self.assertIn("'name' is required", msg)

    def test_external_needs_launch_url(self):
        with self.assertRaises(ManifestError):
            AppManifest.from_dict(valid(launch_url=None))

    def test_bad_url_scheme_rejected(self):
        with self.assertRaises(ManifestError):
            AppManifest.from_dict(valid(launch_url="javascript:alert(1)"))

    def test_community_cannot_self_verify(self):
        with self.assertRaises(ManifestError):
            AppManifest.from_dict(valid(source="community", availability="listed_only",
                                        launch_url=None, verified=True))

    def test_invalid_scope_rejected(self):
        with self.assertRaises(ManifestError):
            AppManifest.from_dict(valid(permissions=["everything"]))

    def test_blank_required_text_is_rejected(self):
        with self.assertRaises(ManifestError):
            AppManifest.from_dict(valid(name="   "))

    def test_url_with_embedded_credentials_is_rejected(self):
        with self.assertRaises(ManifestError):
            AppManifest.from_dict(valid(website_url="https://user:pass@example.org/"))

    def test_malformed_url_is_a_manifest_error(self):
        with self.assertRaises(ManifestError):
            AppManifest.from_dict(valid(website_url="http://[::1"))

    def test_invalid_port_is_a_manifest_error(self):
        with self.assertRaises(ManifestError):
            AppManifest.from_dict(valid(website_url="https://example.org:99999"))

    def test_blank_tag_is_rejected(self):
        with self.assertRaises(ManifestError):
            AppManifest.from_dict(valid(categories=["   "]))

    def test_self_dependency_rejected(self):
        with self.assertRaises(ManifestError):
            AppManifest.from_dict(valid(dependencies=["libreoffice"]))


if __name__ == "__main__":
    unittest.main()
