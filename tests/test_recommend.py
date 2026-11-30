import unittest
from eco.core.manifest import AppManifest
from eco.recommend.engine import recommend
from eco.integrations import registry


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

    def test_unrelated_incompatible_apps_are_not_reported_as_skipped(self):
        unrelated = app(id="unrelated-future", name="Future CAD",
                        audiences=["construction"], min_eco_api=99)
        pkg = recommend(self.catalog + [unrelated], "education")
        self.assertNotIn("unrelated-future", pkg.skipped_incompatible)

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

    def test_transitive_dependencies_are_included(self):
        cat = [
            app(id="root", name="Root", audiences=["education"], dependencies=["middle"]),
            app(id="middle", name="Middle", dependencies=["base"]),
            app(id="base", name="Base"),
        ]
        pkg = recommend(cat, "education")
        self.assertEqual(self.ids(pkg), ["root", "middle", "base"])
        self.assertEqual(pkg.items[1].required_by, ("root",))
        self.assertEqual(pkg.items[2].required_by, ("middle",))

    def test_dependency_cycle_is_reported_without_recursing_forever(self):
        cat = [
            app(id="root", name="Root", audiences=["education"], dependencies=["dep"]),
            app(id="dep", name="Dependency", dependencies=["root"]),
        ]
        pkg = recommend(cat, "education")
        self.assertEqual(self.ids(pkg), ["root", "dep"])
        self.assertEqual(pkg.unresolved_dependencies, {"dep": ["root"]})

    def test_invalid_limit_is_rejected(self):
        with self.assertRaises(ValueError):
            recommend(self.catalog, "education", limit=0)

    def test_deep_dependency_chain_is_iterative_and_bounded(self):
        count = 250
        cat = []
        for index in range(count):
            dependencies = [f"chain-{index + 1:04}"] if index < count - 1 else []
            cat.append(app(
                id=f"chain-{index:04}",
                name=f"Chain {index}",
                audiences=["education"] if index == 0 else [],
                dependencies=dependencies,
            ))
        pkg = recommend(cat, "education")
        self.assertEqual(len(pkg.items), 200)
        self.assertEqual(pkg.items[-1].app.id, "chain-0199")
        self.assertEqual(pkg.unresolved_dependencies, {"chain-0199": ["chain-0200"]})

    def test_limit_cannot_request_an_unbounded_ranked_set(self):
        with self.assertRaises(ValueError):
            recommend(self.catalog, "education", limit=101)

    def test_integrated_app_is_not_actionable_without_adapter(self):
        catalog = [app(
            id="integrated-tool", name="Integrated Tool", source="orb_official",
            availability="integrated", audiences=["education"],
        )]
        registry.clear()
        try:
            self.assertFalse(recommend(catalog, "education").items[0].actionable)

            class Adapter:
                app_id = "integrated-tool"
                def on_install(self, user_id): pass
                def on_uninstall(self, user_id): pass
                def launch_route(self, user_id): return "/tool"
                def health(self): return True, "ok"

            registry.register(Adapter())
            self.assertTrue(recommend(catalog, "education").items[0].actionable)
        finally:
            registry.clear()

    def test_deterministic(self):
        a = recommend(self.catalog, "education", ("documents",))
        b = recommend(list(reversed(self.catalog)), "education", ("documents",))
        self.assertEqual(self.ids(a), self.ids(b))


if __name__ == "__main__":
    unittest.main()
