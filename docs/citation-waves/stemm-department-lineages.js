// Each campus lineage has exactly one published name per year in its observed span.
export function departmentLineages(data){
  const byCampus=new Map();
  for(const [code,paths] of Object.entries(data.campuses)){
    const names=new Map();
    for(const path of paths)for(const [, ,name] of path)names.set(name,path);
    byCampus.set(code,names);
  }
  const path=(code,name)=>byCampus.get(code)?.get(name);
  const describe=segments=>segments.map(([start,end,name])=>
    (start===end ? start : start+"–"+end)+" "+name).join(" → ");
  return {
    path, describe,
    canonical:(code,name)=>path(code,name)?.at(-1)[2]??name,
    at:(code,name,year)=>path(code,name)?.find(([start,end])=>start<=year&&year<=end)?.[2]??name
  };
}
