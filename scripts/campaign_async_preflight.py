"""Separate no-inference PTY proof of delayed AbstractTUI background delivery.

Does not alter the original campaign preflight, room files, or model settings.
The negative control intentionally lacks a reactive source/wake binding.
"""
import argparse
import hashlib
import json
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import theoffice.programs as programs

RUST=r'''use abstracttui::prelude::*;
use std::{cell::RefCell, rc::Rc, sync::mpsc, thread, time::{Duration, Instant}, fs::OpenOptions, io::Write};
fn record(text: &str, elapsed: u128) {
    let mut file=OpenOptions::new().create(true).append(true).open("worker-observations.txt").unwrap();
    writeln!(file,"{} {}ms",text,elapsed).unwrap();
}
fn main() -> abstracttui::base::Result<()> {
    let unbound=std::env::args().any(|a|a=="--unbound");
    let mut app=App::new(Size::new(88,30)); let quit=app.quitter();
    app.mount(move |cx| {
        let (tx,events)=channel_source::<String>(cx);
        let (raw_tx,raw_rx)=mpsc::channel::<String>();
        let cached=Rc::new(RefCell::new(Vec::<String>::new()));
        let draft=cx.signal(String::new());
        Element::new().style(LayoutStyle::column().grow(1.0).padding(Edges::all(1)))
            .shortcut(KeyChord::ctrl(Key::Char('q')),move |_|quit.quit())
            .child(ChatPanel::new(draft,move || {
                let mut all=vec![ChatMessage::assistant("ASYNC PREFLIGHT READY")];
                if unbound {
                    cached.borrow_mut().extend(raw_rx.try_iter());
                    all.extend(cached.borrow().iter().map(|s|ChatMessage::assistant(s)));
                } else { all.extend(events.get().iter().map(|s|ChatMessage::assistant(s))); }
                all
            },move |question| {
                if question!="begin-stream-probe" { return; }
                let tx=tx.clone();let raw_tx=raw_tx.clone();
                thread::spawn(move || {
                    let start=Instant::now();
                    for text in ["BACKGROUND FIRST CHUNK","BACKGROUND SECOND CHUNK"] {
                        thread::sleep(Duration::from_millis(900));
                        if unbound {raw_tx.send(text.to_string()).unwrap();}else{tx.send(text.to_string());}
                        record(text,start.elapsed().as_millis());
                    }
                });
                draft.set(String::new());
            }).assistant_label("Delayed source probe").view(cx)).build()
    })?;
    app.run()
}
'''
ACTIONS=[dict(action='wait_for',text='ASYNC PREFLIGHT READY',timeout=10),
         dict(action='send',text='begin-stream-probe'),dict(action='press',key='Enter'),
         dict(action='wait_for',text='BACKGROUND FIRST CHUNK',timeout=5),
         dict(action='assert_screen',text='BACKGROUND FIRST CHUNK'),
         dict(action='wait_for',text='BACKGROUND SECOND CHUNK',timeout=5),
         dict(action='assert_screen',text='BACKGROUND SECOND CHUNK'),
         dict(action='press',key='Ctrl+Q'),dict(action='wait_exit',timeout=5)]


def negative_control_valid(report):
    terminal=report.get('terminal') or {}
    failed=terminal.get('failed_action') or {}
    index=failed.get('index')
    steps=terminal.get('steps') or []
    # Runner failed_action stores an index, not the original requested text.
    expected_failure=(type(index) is int and 0<=index<len(ACTIONS)
                      and failed.get('action')=='wait_for'
                      and ACTIONS[index].get('text')=='BACKGROUND FIRST CHUNK')
    logs=[f.get('text','') for f in report.get('files',[]) if f.get('path')=='worker-observations.txt']
    produced=all(any(re.search(r'^'+re.escape(marker)+r' \d+ms$', log, re.M) for log in logs)
                 for marker in ('BACKGROUND FIRST CHUNK','BACKGROUND SECOND CHUNK'))
    return (report.get('passed') is False and expected_failure and produced
            and bool(steps and steps[0].get('action')=='wait_for' and steps[0].get('passed')))


def run(output):
    output=Path(output).resolve();output.parent.mkdir(parents=True,exist_ok=True)
    if output.exists(): raise ValueError('Use a fresh receipt path; preserve prior evidence.')
    with tempfile.TemporaryDirectory(prefix='office-async-preflight-') as temp:
        site=Path(temp);(site/'src').mkdir()
        (site/'src/main.rs').write_text(RUST)
        (site/'Cargo.toml').write_text('[package]\nname="office-async-preflight"\nversion="0.1.0"\nedition="2021"\n[dependencies]\nabstracttui="=0.8.0"\n')
        program=dict(command='target/debug/office-async-preflight',build_command='cargo build',environment={'toolchain':'cargo --version'})
        reports={}
        for mode,args in [('channel_source',[]),('unbound_receiver',['--unbound'])]:
            reports[mode]=programs.run(site,program,args=args,timeout=25,terminal_actions=ACTIONS,
                terminal_rows=30,terminal_cols=100,network_enabled=True)
        registry=Path.home()/'.cargo/registry/src'
        sources=[]
        for path in sorted(registry.glob('*/abstracttui-0.8.0/src/reactive/*.rs')):
            if path.name not in ('source.rs','scheduler.rs','signal.rs'):continue
            sources.append(dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
        receipt=dict(recorded_at=datetime.now(timezone.utc).isoformat(),inference_calls=0,room_mutations=False,
                     version='abstracttui=0.8.0',fixture_source=RUST,fixture_sha256=hashlib.sha256(RUST.encode()).hexdigest(),
                     source_evidence=sources,terminal_actions=ACTIONS,reports=reports,
                     scope='Delayed background values become visible through a reactive source without any keyboard input between submit and both output checks; deterministic environment probe, not provider or product acceptance.',
                     controls='Same executable, messages and 900ms delays. Negative control uses a raw std::mpsc receiver polled by the message getter without reactive source/wake binding. This compares binding strategies, not the waker in isolation.',
                     network_note='Network enabled only for declared Cargo dependency preparation; fixture contains no HTTP/model client.')
        positive=reports['channel_source'];negative=reports['unbound_receiver']
        worker_logs={mode:[f for f in report.get('files',[]) if f.get('path')=='worker-observations.txt']for mode,report in reports.items()}
        receipt['worker_observations']=worker_logs
        receipt['result']=dict(reactive_delivery_passed=positive.get('passed') is True,
            negative_failed_as_expected=negative_control_valid(negative),
            positive_clean_exit=positive.get('exit_code')==0 and not positive.get('runner_terminated'),
            no_input_between_delivery_assertions=all(a['action']not in ('send','press')for a in ACTIONS[3:7]))
        output.write_text(json.dumps(receipt,indent=2)+'\n');output.chmod(0o600)
        print(json.dumps(dict(receipt=str(output),result=receipt['result'],failures={m:r.get('error')for m,r in reports.items()},worker_observations=worker_logs)))
        return receipt

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',required=True,type=Path)
    run(parser.parse_args().output)
