import {cohortReport} from './stemm-period-cohort.js';
const files=new Map();
function load(name){
  if(!files.has(name))files.set(name,fetch(new URL('stemm-data/'+name+'.json',import.meta.url)).then(r=>{
    if(!r.ok)throw Error(r.status);return r.json();
  }).catch(e=>{files.delete(name);throw e;}));
  return files.get(name);
}
self.onmessage=async({data:{method,sample,selection}})=>{
  try{
    const variant=method+'-'+sample;
    const [registry,counts,schools,groups,aliases,history,manifest,lineageData]=await Promise.all(
      ['field-registry','field-counts-'+variant,'schools','periods/schools','trend-institutions','school-lifecycle','manifest','department-lineages'].map(load));
    self.postMessage({report:cohortReport({registry,counts,schools,groups,lineageData,aliases:aliases.institutions,events:history.events,model:manifest.models[variant],method,sample,selection})});
  }catch(error){self.postMessage({error:error.message});}
};
