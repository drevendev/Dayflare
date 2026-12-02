"""The historical M0 staging workflow must never compete with native gh-pages."""
from pathlib import Path
import unittest


class M0AcceptedStageOnlyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = (Path(__file__).resolve().parents[1]
                        / '.github/workflows/dayflare-pages.yml').read_text()

    def test_native_pages_is_the_only_deployment_route(self):
        for forbidden in ('pages: write', 'id-token: write', 'deploy-pages',
                          'upload-pages-artifact', 'environment:', '  deploy:',
                          'secrets.', 'has_pages', 'pull_request_target'):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, self.workflow)
        self.assertIn('permissions:\n  contents: read\n  actions: read', self.workflow)

    def test_only_successful_current_master_push_can_stage(self):
        for required in ('branches: [master]',
                         "github.event.workflow_run.conclusion == 'success'",
                         "github.event.workflow_run.event == 'push'",
                         'github.event.workflow_run.head_repository.full_name == github.repository',
                         'ref: ${{ github.event.workflow_run.head_sha }}',
                         'persist-credentials: false',
                         'if [ "$current" != "$SOURCE_COMMIT" ]; then',
                         'test "$current" = "$SOURCE_COMMIT"',
                         'run-id: ${{ github.event.workflow_run.id }}',
                         'name: m0-unpublished-${{ github.event.workflow_run.head_sha }}'):
            with self.subTest(required=required):
                self.assertIn(required, self.workflow)
        self.assertEqual(self.workflow.count("if: steps.preflight.outputs.ready == 'true'"), 4)
        self.assertLess(self.workflow.index('Verify master is still current'),
                        self.workflow.index('Retain verified M0 staging directory'))

    def test_artifact_integrity_and_bounded_nonpublication_are_preserved(self):
        for required in ('Unexpected accepted master artifact inventory',
                         'receipt.get("source_commit") != os.environ["SOURCE_COMMIT"]',
                         'receipt.get("independent_approval") is not False',
                         'digest(archive) != receipt.get("archive_sha256")',
                         'digest(manifest) != receipt.get("manifest_sha256")',
                         'files["release-manifest.json"] != manifest',
                         'print(stage(archive, Path("_pages"), receipt["manifest_sha256"], files))',
                         'name: m0-staged-not-deployed-${{ github.event.workflow_run.head_sha }}',
                         'include-hidden-files: true', 'if-no-files-found: error',
                         'retention-days: 7'):
            with self.subTest(required=required):
                self.assertIn(required, self.workflow)


if __name__ == '__main__':
    unittest.main()
