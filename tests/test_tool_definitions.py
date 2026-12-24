"""Every tool a run can be sent passes AbstractCore's own metadata limits (a description over 200 characters is refused at
the first model call, which fails every run that carries the tool: a longer finish_review description once stopped all QA)."""
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from abstractcore.tools.core import _validate_tool_metadata
from theoffice.engine import Office
from theoffice.tool_offer import RUN_KINDS


class Definitions(unittest.TestCase):
    def test_every_tool_of_every_role_and_run_kind_is_within_the_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            o = Office(tmp, llm=object()); o.new_project('Product', brief='A product.')
            try:
                t = o.create_task('Build', owner='Linus', state='backlog')
                checked = set()
                for name, agent in o.agents.items():
                    for kind in RUN_KINDS:
                        run = dict(id='r', agent=name, kind=kind, task_id=t['id'], status='running', trace=[], cancel=False)
                        for tool_name, fn in o.tools_for(agent, run).items():
                            d = getattr(fn, '_tool_definition', None)
                            if d is None: continue
                            checked.add(tool_name)
                            with self.subTest(tool=tool_name, agent=name, kind=kind):
                                _validate_tool_metadata(name=d.name, description=d.description, when_to_use=d.when_to_use, examples=list(d.examples or []))
                self.assertGreaterEqual(len(checked), 30)
            finally:
                o.pool.shutdown(wait=True); o.preview_sites.shutdown()


if __name__ == '__main__':
    unittest.main()
