import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';

// Match the actual project's gate/hook spelling; this isolated fixture performs
// a real update and collision rather than assigning the expected score.
const html=`<script>
let score=0,shots=[],enemies=[{x:3,alive:true}];
function update(){for(const shot of shots){shot.x++;for(const enemy of enemies){if(enemy.alive&&shot.x===enemy.x){enemy.alive=false;score+=10;}}}}
if(window.__R_TYPE_QA__){window.__rTypeQA={fire:()=>shots.push({x:0}),step:()=>update(),snapshot:()=>({score,alive:enemies.filter(e=>e.alive).length})};}
</script><main>Gated QA fixture</main>`;
const server=createServer((req,res)=>{res.setHeader('Content-Type','text/html');res.end(html);});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
async function run(actions){
 const child=spawn('node',['browser-check.mjs']);let output='',error='';
 child.stdout.on('data',chunk=>output+=chunk);child.stderr.on('data',chunk=>error+=chunk);
 child.stdin.end(JSON.stringify({url:`http://127.0.0.1:${server.address().port}/fixture/index.html`,actions}));
 const code=await new Promise(resolve=>child.on('close',resolve));assert.equal(code,0,error);
 return JSON.parse(output);
}
try{
 const ordinary=await run([{action:'assert',expression:'typeof window.__rTypeQA',expected:'undefined'}]);assert.equal(ordinary.passed,true,JSON.stringify(ordinary));
 const result=await run([
  {action:'init',expression:'window.__R_TYPE_QA__=true;'},
  {action:'assert',expression:'typeof window.__rTypeQA',expected:'object'},
  {action:'evaluate',expression:'window.__rTypeQA.fire();window.__rTypeQA.step();window.__rTypeQA.step();window.__rTypeQA.step();'},
  {action:'assert',expression:'window.__rTypeQA.snapshot()',expected:{score:10,alive:0}},
  {action:'reload'},
  {action:'assert',expression:'typeof window.__rTypeQA',expected:'object'},
  {action:'assert',expression:'window.__rTypeQA.snapshot()',expected:{score:0,alive:1}},
  {action:'assert',expression:'typeof window.__rTypeQA__',expected:'undefined'},
 ]);
 assert.equal(result.passed,true,JSON.stringify(result));assert.equal(result.steps[0].preparation,true);
 const misplaced=await run([{action:'assert',expression:'1',expected:1},{action:'init',expression:'window.__R_TYPE_QA__=true'}]);assert.equal(misplaced.passed,false);assert.match(misplaced.errors.join(' '),/must come before/);
 const tooLarge=await run([{action:'init',expression:' '.repeat(12001)}]);assert.equal(tooLarge.passed,false);assert.match(tooLarge.errors.join(' '),/12000/);
 const wrongHook=await run([{action:'init',expression:'window.__R_TYPE_QA__=true'},{action:'assert',expression:'typeof window.__rTypeQA__',expected:'object'}]);assert.equal(wrongHook.passed,false);assert.equal(wrongHook.steps[1].actual,'undefined');
 console.log('PASS gated QA init before app load, actual update/collision assertions, reload persistence, isolated contexts, exact hook names, and rejected invalid preparation.');
}finally{server.close();}
