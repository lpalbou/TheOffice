// Archived projects release their address. Only current occupants reserve rooms.
export function floorAddresses(office,floorId){
 const floors=office?.floors||[],index=floors.findIndex(f=>f.id===floorId);if(index<0)return [];
 const floor=floors[index],assigned=new Map(Object.entries(office.rooms||{}).filter(([,r])=>r.floor_id===floorId).map(([id,r])=>[r.slot,id]));
 return Array.from({length:9},(_,slot)=>({floor_id:floorId,room_slot:slot,office_slot:index*9+slot,room_number:String(index+1)+String(slot+1).padStart(2,'0'),floor_name:floor.name,specialty:floor.specialty||'',project_id:assigned.get(slot)||null}));
}
export const availableRooms=office=>(office?.floors||[]).flatMap(f=>floorAddresses(office,f.id)).filter(r=>!r.project_id);
