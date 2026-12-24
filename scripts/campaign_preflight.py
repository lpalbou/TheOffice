"""No-inference shared environment proof in a fresh disposable workspace."""
import argparse
import hashlib
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import theoffice.programs as programs

RUST = r'''use abstracttui::prelude::*;
fn main() -> abstracttui::base::Result<()> {
    if !abstracttui::term::have_tty() { panic!("Interactive terminal required"); }
    let mut app = App::new(Size::new(88, 30));
    let quit = app.quitter();
    app.mount(move |cx| {
        let messages = cx.signal(vec![ChatMessage::assistant("PREFLIGHT READY. Type into the focused composer; Enter submits; Ctrl+Q quits.")]);
        let draft = cx.signal(String::new());
        Element::new().style(LayoutStyle::column().grow(1.0).padding(Edges::all(1)))
            .shortcut(KeyChord::ctrl(Key::Char('q')), move |_| quit.quit())
            .child(ChatPanel::new(draft, move || messages.get(), move |question| {
                messages.update(|m| m.push(ChatMessage::assistant(
                    if question == "focus-and-submit" { "SUBMISSION CONFIRMED" } else { "UNEXPECTED INPUT" })));
                draft.set(String::new());
            }).assistant_label("Environment probe").view(cx)).build()
    })?;
    app.run()
}
'''
PYTHON = '''import inspect, json
from importlib.metadata import version
from abstractcore import create_llm
from abstractcore.providers.openai_compatible_provider import OpenAICompatibleProvider
print(json.dumps({"abstractcore":version("abstractcore"), "create_llm_signature":str(inspect.signature(create_llm)), "generate_signature":str(inspect.signature(OpenAICompatibleProvider.generate))}))
print("SDK IMPORT READY")
'''
ACTIONS = [dict(action='wait_for', text='PREFLIGHT READY', timeout=15),
           dict(action='send', text='focus-and-submit'),
           dict(action='assert_screen', text='focus-and-submit'),
           dict(action='press', key='Enter'),
           dict(action='wait_for', text='SUBMISSION CONFIRMED', timeout=15),
           dict(action='assert_screen', text='SUBMISSION CONFIRMED'),
           dict(action='send', text='\x11'), dict(action='wait_exit', timeout=10)]


def run(output, dependency_network=False):
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='office-common-preflight-') as temp:
        site = Path(temp); (site/'src').mkdir()
        (site/'Cargo.toml').write_text('[package]\nname="office-environment-preflight"\nversion="0.1.0"\nedition="2021"\n[dependencies]\nabstracttui="=0.8.0"\n')
        (site/'src/main.rs').write_text(RUST); (site/'probe.py').write_text(PYTHON)
        sdk = programs.run(site, dict(command='python3 probe.py'), timeout=45, expect_output='SDK IMPORT READY', network_enabled=False)
        tui = programs.run(site, dict(command='target/debug/office-environment-preflight',
                                     build_command='cargo build' if dependency_network else 'cargo build --offline', environment={'toolchain':'cargo --version'}),
                           timeout=60, terminal_actions=ACTIONS, terminal_rows=30, terminal_cols=100, network_enabled=dependency_network)
        receipt = dict(recorded_at=datetime.now(timezone.utc).isoformat(), inference_calls=0,
                       rust_widget_version='0.8.0', fixture_sha256=hashlib.sha256(RUST.encode()).hexdigest(),
                       fixture_source=RUST, terminal_actions=ACTIONS, sdk_import=sdk, rust_tui=tui,
                       scope='Shared environment only: fresh compilation, real PTY, initial focus, text input, actual Enter callback and clean quit. No provider or product acceptance claims.')
        output.write_text(json.dumps(receipt, indent=2)+'\n'); output.chmod(0o600)
        print(json.dumps(dict(receipt=str(output),sdk_passed=sdk.get('passed'),tui_passed=tui.get('passed'),
                              tui_failure_stage=tui.get('failure_stage'),tui_error=tui.get('error'))),flush=True)
        return receipt


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--allow-dependency-network',action='store_true')
    args=parser.parse_args();run(args.output,args.allow_dependency_network)
