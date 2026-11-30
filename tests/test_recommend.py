import unittest
from eco.core.manifest import AppManifest
from eco.recommend.engine import recommend


def app(**over):
    base = dict(id="a", name="A", version="1", source="external", availability="external",
                summary="s", publisher="p", launch_url="https://example.org/")
    base.update(over)
    return AppManifest.from_dict(base)


class RecommendTests(unittest.TestCase):
    def setUp(self):
        self.catalog = [
            app(id="office", name="Office", audiences=["education", "freelancing"], capabilities=["documents"]),
            app(id="planner", name="Planner", audiences=["education"], capabilities=["scheduling"],
                dependencies=["office"]),
            app(id="cad", name="CAD", audiences=["construction"], capabilities=["design"]),
            app(id="future", name="Future", availability="listed_only", launch_url=None,
                audiences=["education"], capabilities=["documents"]),
            app(id="newer", name="Newer", audiences=["education"], min_eco_api=99),
        ]

    def ids(self, pkg):
        return [i.app.id for i in pkg.items]

    def test_only_matching_apps_recommended(self):
        pkg = recommend(self.catalog, "construction")
        self.assertEqual(self.ids(pkg), ["cad"])

    def test_empty_when_nothing_matches(self):
        self.assertEqual(recommend(self.catalog, "retail").items, [])

    def test_needs_raise_score_and_reasons_are_real(self):
        pkg = recommend(self.catalog, "education", ("documents",))
        office = next(i for i in pkg.items if i.app.id == "office")
        planner = next(i for i in pkg.items if i.app.id == "planner")
        self.assertIn("Covers documents", office.reasons)
        self.assertGreater(office.score, planner.score)
        self.assertEqual(self.ids(pkg)[0] in ("office", "future"), True)

    def test_listed_only_is_not_actionable(self):
        pkg = recommend(self.catalog, "education", ("documents",))
        item = next(i for i in pkg.items if i.app.id == "future")
        self.assertFalse(item.actionable)

    def test_incompatible_apps_skipped_and_reported(self):
        pkg = recommend(self.catalog, "education")
        self.assertNotIn("newer", self.ids(pkg))
        self.assertIn("newer", pkg.skipped_incompatible)

    def test_dependencies_pulled_in_from_catalog(self):
        cat = [app(id="office", name="Office", capabilities=["documents"]),
               app(id="planner", name="Planner", audiences=["education"], dependencies=["office"])]
        pkg = recommend(cat, "education")
        self.assertEqual(self.ids(pkg), ["planner", "office"])
        dep = pkg.items[1]
        self.assertEqual(dep.required_by, ("planner",))
        self.assertEqual(dep.score, 0)

    def test_missing_dependency_reported_not_invented(self):
        cat = [app(id="xx", name="X", audiences=["retail"], dependencies=["ghost"])]
        pkg = recommend(cat, "retail")
        self.assertEqual(pkg.unresolved_dependencies, {"xx": ["ghost"]})
        self.assertEqual(self.ids(pkg), ["xx"])

    def test_deterministic(self):
        a = recommend(self.catalog, "education", ("documents",))
        b = recommend(list(reversed(self.catalog)), "education", ("documents",))
        self.assertEqual(self.ids(a), self.ids(b))


if __name__ == "__main__":
    unittest.main()
