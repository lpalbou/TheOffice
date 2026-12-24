// Room themes, as data. Each office (project room) keeps one of these names (`project.theme`, saved by the engine) and
// looks like its own place: the palette paints the room's shared materials (walls, floor, desks, chairs, monitors, the
// boards' felt, the sofa), `surfaces` gives the floor (and some walls) a procedural pattern, `light` sets the room's
// sky, sun and fill and at most three warm lamps, `window` is how the back wall opens to the outside, and `decor` lists
// the props that make the place, each where it stands. The functional furniture (desks and monitors per agent, the task
// board, the left wall's boards, the meeting table, the backup power unit) never moves: decor only takes the room's free
// spots (the corners, the strips along the right wall, the back wall beside the board, the desk tops, the front edge
// and the air above the walls), which stay out of walking routes and camera framings (tests/room-themes-browser.mjs).
// Each theme also brings one game for the team's time off (GAMES below; static/off-time.js plays it): a ping-pong table
// or a table football in the front strip beside Riley's desk, or a dartboard in the left wall's gap between its two
// boards.
// A crate stack lists [dx, dz, y, size, turn] per crate. room-decor.js builds a theme from this data; nothing here depends on three.js, so the settings dialog reads it too.
//
// Room coordinates: x runs left to right (-11 to 11), z back to front (-8 at the back wall, +8 at the open front), y up.
// The back wall is free at x -11..-6.4 and 7..11 (the board takes the middle); the left wall belongs to the boards.
export const THEME_NAMES=['atelier','midnight','daylight','forge','greenhouse','loft'];
export const DEFAULT_THEME='atelier';
// The games, by decor kind. A table stands at `at` [x, z] with its long side along x (`turn` 0) or along z (`turn`
// π/2); ping-pong players stand at its two ends, table-football players at its two long sides, facing each other. The
// dartboard hangs on the left wall at `at` [z, height] and is thrown at from `throw` metres. `title` is what the
// pointer shows over it in the room (a click on it opens the game view).
export const GAMES={'ping-pong':{length:2.2,width:1.2,height:.76,players:2,title:'Ping-pong table'},'table-football':{length:1.3,width:.75,height:.88,players:2,title:'Table football'},dartboard:{radius:.23,throw:2.2,players:1,title:'Dartboard'}};
export const themeName=name=>THEME_NAMES.includes(name)?name:DEFAULT_THEME;

const DESK_LAMPS=(color,glow)=>({kind:'desk-lamp',color,glow});
export const ROOM_THEMES={
 atelier:{
  label:'Atelier',detail:'Warm cream & sage, light wood, plants',
  palette:{wall:'#bcc7ba',floor:'#b0b2a1',base:'#52635c',trim:'#6e7767',wood:'#c2a887',metal:'#455b58',board:'#304b46',bezel:'#304546',
   chair:['#435e59'],chairBack:['#526f64'],sofa:'#7d9888',sofaBack:'#8ca493',cushion:'#a9b9a2',cream:'#e0ddc9',accent:'#cfac61'},
  surfaces:{floor:{pattern:'planks',size:4.2,colors:['#b4b6a5','#aeb09f','#b8b9a8'],seam:'#959d8d',plank:1.05}},
  light:{sky:'#e5eee3',ground:'#758580',ambient:2,sun:{color:'#fff1d6',intensity:3.1,direction:[-9,20,10]},fill:{color:'#b7d7e4',intensity:1.2},exposure:1.15,lamps:[]},
  window:{style:'tall',glass:'#d4e4db',glow:'#b6d3ca',frame:'#e0ddc9'},
  decor:[
   {kind:'slats',from:-7.9,to:-6.7},
   {kind:'rug',shape:'round',at:[0,.3],size:[4.6,3.68],colors:['#7b9587']},
   {kind:'plant',type:'bush',at:[-9.6,-6.5],scale:1.3,pot:'cream'},{kind:'plant',type:'bush',at:[9.7,-6.4],scale:1.4,pot:'cream'},
   {kind:'plant',type:'bush',at:[-9.7,6.4],scale:1.1,pot:'cream'},{kind:'plant',type:'bush',at:[9.7,6.4],scale:1.2,pot:'cream'},
   {kind:'desk-plant',type:'bush',pot:'cream'},
   {kind:'print',art:'botanical',at:[7.75,3.05],size:[.86,1.16]},
   {kind:'ping-pong',at:[-5,7],top:'#3d6b5f',frame:'#2f3b37'},
  ],
  backup:{lamp:'#ff9238'},
  backdrop:'radial-gradient(ellipse at 45% 40%,#303f43,#202c31 65%,#1c262c)'},
 midnight:{
  label:'Midnight',detail:'Night studio: navy, neon edges, city lights',
  palette:{wall:'#26344e',floor:'#2a2f39',base:'#0f131a',trim:'#141a24',wood:'#3b3330',metal:'#2b3440',board:'#141e2b',bezel:'#0e141e',
   chair:['#2e3a4f'],chairBack:['#36445c'],sofa:'#2c3550',sofaBack:'#343f5e',cushion:'#46527a',cream:'#c9cfdc',accent:'#46e0ff',accent2:'#ff4fb0'},
  finish:{floor:{roughness:.42},wood:{roughness:.5}},
  surfaces:{floor:{pattern:'tiles',size:2,tile:1,colors:['#2d323d','#282c36','#323743'],seam:'#181b22'},wall:{pattern:'panels',size:2.4,panel:.6,colors:['#28364f','#233049'],seam:'#18223a'}},
  light:{sky:'#6a82bb',ground:'#1a1f2c',ambient:1.75,sun:{color:'#9ab8ff',intensity:2.5,direction:[-6,18,12]},fill:{color:'#6f84d6',intensity:1},exposure:1.2,
   lamps:[{at:[-6,1.9,.5],color:'#ffb15c',intensity:10,distance:7},{at:[6,1.9,.5],color:'#ffb15c',intensity:10,distance:7},{at:[1.05,1.75,5.1],color:'#ffb15c',intensity:6,distance:5.5}]},
  window:{style:'city',frame:'#0b0f17',sky:['#0b1430','#1c2b5a'],lights:['#ffd27a','#9fd8ff','#ffe9b8']},
  decor:[
   {kind:'neon',board:'#46e0ff',wall:'#ff4fb0'},
   DESK_LAMPS('#1b2230',true),
   {kind:'rug',shape:'round',at:[0,.3],size:[4.6,3.68],colors:['#27304a','#3a4670']},
   {kind:'floor-lamp',style:'arc',at:[10.05,4.35],glow:'#ffcf8a'},
   {kind:'plant',type:'fern',at:[-9.6,-6.5],scale:1.3,pot:'black',leaves:['#2f5a4a','#3b6b56']},{kind:'plant',type:'bush',at:[-9.7,6.4],scale:1,pot:'black',leaves:['#2f5a4a','#3b6b56']},
   {kind:'plant',type:'tall',at:[9.7,-6.4],scale:1.15,pot:'black',leaves:['#2f5a4a','#3b6b56']},{kind:'plant',type:'snake',at:[9.7,6.4],scale:1.1,pot:'black'},
   {kind:'table-football',at:[4.6,6.8],turn:Math.PI/2,body:'#1b2433',field:'#2e6a52',teams:['#46e0ff','#ff4fb0']},
  ],
  backup:{lamp:'#ffa040'},
  backdrop:'radial-gradient(ellipse at 45% 40%,#1d2742,#121a2e 65%,#0b1020)'},
 daylight:{
  label:'Daylight',detail:'Scandinavian: white, pale ash, big sunlight',
  palette:{wall:'#f1f0ea',floor:'#e2d5bd',base:'#c9c1b2',trim:'#d8d1c3',wood:'#e9dcc5',metal:'#c9cdca',board:'#3f515b',bezel:'#eceeeb',
   chair:['#f2b6a3','#a8d4c8','#f4d58c','#b6c4ec','#e8b3cf'],sofa:'#c6d4dc',sofaBack:'#d2dde3',cushion:'#f2c7b3',cream:'#ffffff',accent:'#ef9f88'},
  surfaces:{floor:{pattern:'planks',size:2.8,plank:.35,colors:['#e6dac3','#ded0b6','#e9dfca','#dccdb2'],seam:'#c9b99c'}},
  light:{sky:'#ffffff',ground:'#c8bfac',ambient:2.2,sun:{color:'#fff6e0',intensity:4.2,direction:[-12,22,6]},fill:{color:'#dbeeff',intensity:1.3},exposure:1,lamps:[]},
  window:{style:'wide',glass:'#e9f4fb',glow:'#ffffff',frame:'#ffffff'},
  decor:[
   {kind:'rug',shape:'rect',at:[0,.3],size:[5.4,3.9],pattern:'stripes',colors:['#f4efe6','#f2c7b3','#a8d4c8','#f4d58c']},
   {kind:'pendant',style:'paper',at:[[9.3,3.35,.2],[9.65,3.8,1.3],[9.2,3.05,2.4]]},
   {kind:'plant',type:'tall',at:[9.7,-6.4],scale:1.45,pot:'white'},{kind:'plant',type:'tall',at:[9.7,6.4],scale:1.3,pot:'white'},
   {kind:'plant',type:'fern',at:[-9.7,6.4],scale:1.1,pot:'white'},{kind:'plant',type:'fern',at:[-9.6,-6.5],scale:1.25,pot:'white'},
   {kind:'desk-plant',type:'succulent',pot:'white'},
   {kind:'ping-pong',at:[5,7],top:'#6f9fc0',frame:'#e4e1da'},
  ],
  backup:{lamp:'#ff8a2a'},
  backdrop:'radial-gradient(ellipse at 45% 40%,#4a5b60,#34444a 65%,#28363b)'},
 forge:{
  label:'Forge',detail:'Workshop: brick, concrete, black steel, cage lamps',
  palette:{wall:'#7a3f2e',floor:'#8e8c87',base:'#3a3b3d',trim:'#26282a',wood:'#25282b',metal:'#1b1d1f',board:'#24302e',bezel:'#141516',
   chair:['#6e4a33'],chairBack:['#7d5640'],sofa:'#5a5048',sofaBack:'#62574e',cushion:'#8a6f4f',cream:'#c9b79c',accent:'#e0782a',accent2:'#e8b93a'},
  finish:{wood:{roughness:.42,metalness:.6},metal:{roughness:.45,metalness:.7},trim:{roughness:.5,metalness:.55}},
  surfaces:{floor:{pattern:'concrete',size:4,colors:['#908e89','#86847f','#9a9893'],seam:'#6f6d69',joint:2},wall:{pattern:'brick',size:2,brick:[.5,.2],colors:['#7c3f2d','#874a35','#6f3627','#8f5038'],seam:'#b5a896'}},
  light:{sky:'#d9c2a0',ground:'#4a3c30',ambient:1.45,sun:{color:'#ffd29a',intensity:2.3,direction:[-10,18,6]},fill:{color:'#9fb3c8',intensity:.8},exposure:1.1,
   lamps:[{at:[-6,1.9,.5],color:'#ffb066',intensity:9,distance:6.5},{at:[6,3.05,3.9],color:'#ffb066',intensity:13,distance:7.5},{at:[9.35,3.1,1.2],color:'#ffb066',intensity:10,distance:6}]},
  window:{style:'factory',glass:'#e6dcc4',glow:'#f1dfb5',frame:'#1d1f21'},
  decor:[
   {kind:'tool-wall',at:[-8.85,2.05],size:[3.4,1.6]},
   {kind:'pendant',style:'cage',at:[[6,3.2,3.9],[9.35,3.3,.2],[9.35,3.3,2.2]]},
   {kind:'beams',style:'steel'},
   {kind:'crates',at:[-9.9,-6.8],stack:[[-.45,.05,0,.8,0],[.4,-.05,0,.7,.14],[-.4,.08,.8,.6,-.1]]},
   {kind:'crates',at:[9.95,6.4],stack:[[-.1,.1,0,.8,.06],[.5,-.15,0,.55,-.12]]},
   {kind:'drum',at:[10.2,-4.65]},
   {kind:'hazard',at:[10.42,-3.25],size:[1.05,1.65]},
   {kind:'plant',type:'bush',at:[-9.7,6.4],scale:1,pot:'black',leaves:['#4f6b3e','#5e7a47']},{kind:'plant',type:'tall',at:[9.7,-6.4],scale:1.2,pot:'concrete',leaves:['#55703f','#6a8250']},
   DESK_LAMPS('#1d1f21',true),
   {kind:'dartboard',at:[.1,1.72],back:'#2a2420',line:'#e8b93a'},
  ],
  backup:{lamp:'#ff6a1a'},
  backdrop:'radial-gradient(ellipse at 45% 40%,#3b3530,#29241f 65%,#1e1a17)'},
 greenhouse:{
  label:'Greenhouse',detail:'Glass roof, decking, trellis, plants everywhere',
  palette:{wall:'#e1e9d6',floor:'#9a7350',base:'#5b4a3a',trim:'#f3f5ef',wood:'#b98e62',metal:'#e6e9e2',board:'#2e4a3a',bezel:'#2b3a33',
   chair:['#7aa36f'],chairBack:['#88b07c'],sofa:'#c5b48f',sofaBack:'#cdbd98',cushion:'#e9e1c8',cream:'#f5f3ea',accent:'#c4673f'},
  surfaces:{floor:{pattern:'decking',size:2.4,plank:.3,colors:['#9c7552','#a17b57','#93704f','#a8825d'],seam:'#4f3b2a'},wall:{pattern:'trellis',size:1.2,colors:['#e1e9d6'],lattice:'#fbfcf8',leaves:['#6f9b5c','#8bb36f','#5c8a4f']}},
  light:{sky:'#effbe7',ground:'#7d9a6e',ambient:2.35,sun:{color:'#f4ffe6',intensity:3.7,direction:[-4,24,8]},fill:{color:'#d6f0cc',intensity:1.2},exposure:1.1,lamps:[]},
  window:{style:'glasshouse',glass:'#d9eedb',glow:'#e8f7e4',frame:'#f6f8f3'},
  decor:[
   {kind:'canopy',glass:'#e4f4e2',ribs:'#f6f8f3'},
   {kind:'vines',colors:['#5f8f4e','#77a65f']},
   {kind:'plant',type:'fern',at:[-9.6,-6.5],scale:1.35,pot:'terracotta'},{kind:'plant',type:'cactus',at:[-9.7,6.4],scale:.85,pot:'terracotta'},
   {kind:'plant',type:'palm',at:[9.7,-6.4],scale:1.45,pot:'terracotta'},{kind:'plant',type:'bush',at:[9.7,6.4],scale:1.55,pot:'terracotta',leaves:['#3f7a45','#5c9a52']},
   {kind:'plant',type:'snake',at:[10.15,-4.65],scale:1,pot:'terracotta'},{kind:'plant',type:'tall',at:[10.05,4.35],scale:1.2,pot:'terracotta'},
   {kind:'plant',type:'fern',at:[-10.3,-.6],scale:.95,pot:'terracotta'},
   {kind:'planter',at:[-5,7.45],size:[2.8,.6],flowers:['#f2c14e','#e86f5d','#f4f1e6']},{kind:'planter',at:[5,7.45],size:[2.8,.6],flowers:['#c77dd8','#f2c14e','#e86f5d']},
   {kind:'desk-plant',type:'cactus',pot:'terracotta'},
   {kind:'table-football',at:[-2.9,6.4],turn:Math.PI/2,body:'#a77d52',field:'#4f8f4a',teams:['#e86f5d','#f2c14e']},
  ],
  backup:{lamp:'#ffb347'},
  backdrop:'radial-gradient(ellipse at 45% 40%,#3f5a44,#2b4231 65%,#1f3226)'},
 loft:{
  label:'Loft',detail:'Raw loft: beams, arched windows, leather, rust red',
  palette:{wall:'#d6cbbd',floor:'#8b5e3b',base:'#4a3426',trim:'#3b2a20',wood:'#7a4f32',metal:'#2b2b2b',board:'#2b2a28',bezel:'#1e1e1e',
   chair:['#9c4a32'],chairBack:['#ab553b'],sofa:'#6b3a22',sofaBack:'#74412a',cushion:'#8a5034',cream:'#efe6d8',accent:'#b5452a'},
  finish:{sofa:{roughness:.42},sofaBack:{roughness:.42},cushion:{roughness:.45}},
  surfaces:{floor:{pattern:'chevron',size:1.6,colors:['#8f6140','#835737','#9a6a46','#7c5233'],seam:'#5a3b25'},wall:{pattern:'brick',size:2,brick:[.5,.2],colors:['#dcd2c5','#d3c8ba','#e2d9cd','#cfc3b4'],seam:'#eee8df'}},
  light:{sky:'#f4e3cc',ground:'#5e4636',ambient:1.75,sun:{color:'#ffe0b0',intensity:3,direction:[-14,16,4]},fill:{color:'#c8d4e0',intensity:.9},exposure:1.12,
   lamps:[{at:[10.05,2.15,4.35],color:'#ffbe7a',intensity:8,distance:7},{at:[6,3,3.9],color:'#ffbe7a',intensity:9,distance:7},{at:[9.35,3.1,1.2],color:'#ffbe7a',intensity:7,distance:6}]},
  window:{style:'arched',glass:'#e8e2d2',glow:'#fff3dc',frame:'#1f1f1f'},
  decor:[
   {kind:'beams',style:'timber'},
   {kind:'poster',art:'sun',at:[-7.05,2.75],size:[.86,1.24]},{kind:'poster',art:'stripes',at:[7.52,3.15],size:[.74,1.04]},
   {kind:'pendant',style:'edison',at:[[6,3.2,3.9],[9.35,3.35,.6],[9.35,3.1,1.8]]},
   {kind:'floor-lamp',style:'tripod',at:[10.05,4.35],glow:'#ffd9a0'},
   {kind:'armchair',at:[9.7,6.4]},
   {kind:'rug',shape:'rect',at:[0,.3],size:[5.2,3.7],pattern:'persian',colors:['#7a2e24','#c9a36a','#2d3b52','#e8dcc4']},
   {kind:'plant',type:'fern',at:[-9.7,6.4],scale:1.2,pot:'rust',leaves:['#38553a','#46663f']},{kind:'plant',type:'bush',at:[-9.6,-6.5],scale:.95,pot:'concrete'},
   {kind:'plant',type:'tall',at:[9.7,-6.4],scale:1.25,pot:'rust',leaves:['#38553a','#46663f']},
   {kind:'desk-plant',type:'succulent',pot:'concrete'},
   {kind:'dartboard',at:[.1,1.72],back:'#3b2a20',line:'#c9a36a'},
  ],
  backup:{lamp:'#ff7b3a'},
  backdrop:'radial-gradient(ellipse at 45% 40%,#463a33,#30271f 65%,#231c17)'},
};
// Five swatches that sum up a theme in the settings dialog: walls, floor, desks, chairs and its accent.
export function themeSwatches(name){const p=ROOM_THEMES[themeName(name)].palette;return [p.wall,p.floor,p.wood,[].concat(p.chair)[0],p.accent];}
