"use strict";
const el = id => document.getElementById(id);
const coords = ["x0","y0","x1","y1"].map(el);
const grayCoords = ["gx0","gy0","gx1","gy1"].map(el);
let grayInfo=null;
const defaultROI = [0.4,0.5,0.6,0.7];
const mediaTypes = ["image/jpeg","image/png","image/webp"];
let photo = null, previewURL = null, generation = 0, ready = false, busy = false, result = null, drag = null;
let carbonAvailability="loading", supportedTextures=new Set();
const textureLabels={"clay loam":"Clay loam",clayey:"Clayey",other:"Other",sandy:"Sandy","sandy clay":"Sandy clay","sandy loam":"Sandy loam",silty:"Silty","silty clay":"Silty clay"};
const carbonReasons={
  operator_disabled:"Carbon prediction is disabled by the service operator.",
  invalid_configuration:"Carbon prediction is temporarily unavailable (configuration).",
  artifact_verification_failed:"Carbon model integrity verification failed. Colour analysis remains available.",
  artifact_incompatible:"Carbon models are incompatible with this service configuration.",
  incompatible_features:"The extracted features do not match the model requirements.",
  raw_image_quality_review:"No carbon estimate: the uncorrected soil region did not pass the image quality checks. Review the region or use another photo.",
  prediction_failed:"No carbon estimate: the model could not evaluate these features.",
  texture_not_provided:"No texture supplied; image-only model used.",
  texture_unseen:"Texture not recognized by the frozen model; image-only model used.",
  texture_low_support:"This texture has insufficient training support; image-only model used.",
  texture_domain_unavailable:"Texture applicability is not calibrated; image-only model used."
};
function reasonText(reason,fallback){return carbonReasons[reason]||fallback;}
function syncCarbon(){
  const enabled=carbonAvailability==="experimental";
  el("carbon-request").disabled=busy||!enabled;
  el("texture").disabled=busy||!enabled||!el("carbon-request").checked;
  const t=el("texture").value;
  el("texture-note").textContent=!enabled?"Colour characterization remains available.":!el("carbon-request").checked?"Enable experimental carbon estimation to select texture.":!t?"No texture required. The image-only model will be used.":supportedTextures.has(t)?"Texture-enhanced estimation will be attempted.":"This texture has insufficient or unavailable support; the image-only model will be used.";
}
async function discoverCarbon(){
  const controller=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),8000);
  try{
    const response=await fetch("/api/v1/models",{cache:"no-store",signal:controller.signal});
    if(!response.ok)throw new Error("metadata request failed");
    const m=await response.json();
    carbonAvailability=["experimental","disabled","unavailable"].includes(m.carbon_prediction)?m.carbon_prediction:"unavailable";
    if(carbonAvailability==="experimental"){
      const categories=Array.isArray(m.carbon_texture_categories)?m.carbon_texture_categories:[];
      supportedTextures=new Set(Array.isArray(m.carbon_supported_textures)?m.carbon_supported_textures:[]);
      for(const value of categories){
        if(!Object.hasOwn(textureLabels,value))continue;
        const option=document.createElement("option");option.value=value;
        option.textContent=textureLabels[value]+(supportedTextures.has(value)?"":" — image-only fallback");
        el("texture").append(option);
      }
      el("carbon-request").checked=true;
      el("carbon-availability").textContent="Experimental carbon models available. You can opt out below.";
    }else{
      el("carbon-availability").textContent=reasonText(m.carbon_prediction_reason,carbonAvailability==="disabled"?"Carbon prediction is disabled.":"Carbon prediction is unavailable. Colour analysis remains available.");
    }
  }catch{
    carbonAvailability="unavailable";
    el("carbon-availability").textContent="Could not check carbon availability. Colour analysis remains available; reload the page to retry.";
  }finally{clearTimeout(timeout);sync();}
}
function say(text) { el("message").textContent = text; }
function roi(inputs=coords) {
  const values = inputs.map(input => input.valueAsNumber);
  const [x0,y0,x1,y1] = values;
  return values.every(Number.isFinite) && x0>=0 && y0>=0 && x1<=1 && y1<=1 && x0<x1 && y0<y1 ? values : null;
}
function drawBox(box, r) {
  if (!r) { box.hidden=true; return; }
  const [x0,y0,x1,y1]=r;
  box.hidden=false;
  box.style.left=(100*x0)+"%"; box.style.top=(100*y0)+"%";
  box.style.width=(100*(x1-x0))+"%"; box.style.height=(100*(y1-y0))+"%";
}
function sync() {
  drawBox(el("roi-box"),roi());
  el("analyze").disabled=!ready||busy||!roi()||(el("gray").checked&&el("manual-gray").checked&&!roi(grayCoords));
  el("detect-gray").disabled=!ready||busy;
  el("check-gray").disabled=!ready||busy||!el("manual-gray").checked||!roi(grayCoords);
  grayCoords.forEach(i=>i.disabled=busy||!el("manual-gray").checked);
  syncCarbon();
}
function normalized(rect,w,h){return [rect[0]/w,rect[1]/h,rect[2]/w,rect[3]/h];}
function showGray(info,w,h){
  grayInfo=info;el("gray-patches").replaceChildren();
  if(!info){drawBox(el("gray-box"),null);return;}
  const region=normalized(info.rect,w,h);
  drawBox(el("gray-box"),region);
  if(!el("manual-gray").checked)grayCoords.forEach((input,i)=>input.value=Number(region[i].toFixed(6)));
  for(const rect of info.patch_rects||[]){
    const box=document.createElement("div");box.className="gray-patch";el("gray-patches").append(box);
    drawBox(box,normalized(rect,w,h));
  }
  const d=info.ramp_diagnostics||{};
  el("gray-info").textContent=info.source.replaceAll("_"," ")+": "+(info.usable?"ramp accepted for correction":"not accepted; inspect or select manually")+(Number.isFinite(d.corr)?" · correlation "+d.corr.toFixed(3)+" · contrast "+d.contrast.toFixed(1):"");
}
function editGray(){
  grayInfo=null;el("gray-patches").replaceChildren();drawBox(el("gray-box"),roi(grayCoords));
  el("gray-info").textContent="Manual strip not checked. Click Check manual strip or analyze with grey correction enabled.";
  invalidate();sync();
}
async function inspectGray(manual){
  if(!ready||busy)return;
  const region=manual?roi(grayCoords):null;if(manual&&!region)return;
  const id=generation;
  if(!manual)el("manual-gray").checked=false;
  busy=true;disableControls(true);invalidate();sync();say("Inspecting grey reference…");
  try{
    const suffix=manual?"?"+new URLSearchParams({gray_roi:region.join(",")}):"";
    const response=await post("/api/v1/gray-preview"+suffix,photo);
    const r=await response.json();if(id!==generation)return;
    showGray(r.gray_region,r.image_width,r.image_height);
    say("Grey region inspection finished. Review the overlay before analysis.");
  }catch(error){if(id===generation){showGray(null);el("gray-info").textContent="Grey inspection failed.";say(error.message);}}
  finally{if(id===generation){busy=false;disableControls(false);sync();}}
}
function invalidate() { result=null; el("results").hidden=true; el("placeholder").hidden=false; el("used-box").hidden=true; }
function setROI(r) { coords.forEach((input,i)=>input.value=Number(r[i].toFixed(3))); invalidate(); sync(); }
function revokePreview() { if(previewURL) URL.revokeObjectURL(previewURL); previewURL=null; el("preview").removeAttribute("src"); }
async function post(path, file) {
  const response=await fetch(path,{method:"POST",headers:{"Content-Type":file.type},body:file,cache:"no-store"});
  if(!response.ok) {
    let detail="";
    try { const error=await response.json(); if(typeof error.detail==="string") detail=error.detail; } catch {}
    throw new Error(response.status===503 ? "Service busy. Please try again." : "Request rejected ("+response.status+(detail?": "+detail.replaceAll("_"," "):"")+")");
  }
  return response;
}
el("photo").addEventListener("change",async()=>{
  const id=++generation; photo=null; ready=false; busy=false; drag=null; invalidate(); revokePreview(); showGray(null); el("manual-gray").checked=false; grayCoords.forEach(i=>i.value=""); el("gray-info").textContent="Use Detect automatically to inspect the suggested strip.";
  el("preview-area").hidden=true; sync();
  const file=el("photo").files[0];
  if(!file){say("Choose a photograph to begin.");return;}
  if(!mediaTypes.includes(file.type)||!file.size||file.size>8*1024*1024){say("Choose a JPEG, PNG or WebP image up to 8 MiB.");return;}
  photo=file; say("Preparing oriented preview…");
  try {
    const response=await post("/api/v1/preview",file);
    const blob=await response.blob();
    if(id!==generation)return;
    const url=URL.createObjectURL(blob); previewURL=url;
    el("preview").src=url;
    await el("preview").decode();
    if(id!==generation)return;
    el("preview-area").hidden=false; ready=true; setROI(defaultROI); say("Choose a region and analyze.");
  } catch(error){ if(id===generation){ready=false;revokePreview();say(error.message);sync();} }
});
coords.forEach(input=>input.addEventListener("input",()=>{invalidate();sync();}));
el("gray").addEventListener("change",()=>{invalidate();sync();});
el("carbon-request").addEventListener("change",()=>{invalidate();sync();});
el("texture").addEventListener("change",()=>{invalidate();sync();});
el("manual-gray").addEventListener("change",()=>{
  if(el("manual-gray").checked)editGray();else{showGray(null);el("gray-info").textContent="Click Detect automatically to inspect the strip.";invalidate();sync();}
});
grayCoords.forEach(input=>input.addEventListener("input",editGray));
el("detect-gray").addEventListener("click",()=>inspectGray(false));
el("check-gray").addEventListener("click",()=>inspectGray(true));
el("reset").addEventListener("click",()=>setROI(defaultROI));
function point(event){const rect=el("stage").getBoundingClientRect();return [Math.max(0,Math.min(1,(event.clientX-rect.left)/rect.width)),Math.max(0,Math.min(1,(event.clientY-rect.top)/rect.height))];}
el("stage").addEventListener("pointerdown",event=>{
  if(!ready||busy||!event.isPrimary||event.button!==0)return;
  drag={start:point(event),id:event.pointerId,gray:el("manual-gray").checked}; el("stage").setPointerCapture(event.pointerId);
});
function updateDrag(event){
  if(!drag||drag.id!==event.pointerId)return;
  const [x,y]=point(event),[a,b]=drag.start;
  if(Math.abs(x-a)<.005||Math.abs(y-b)<.005)return;
  const r=[Math.min(x,a),Math.min(y,b),Math.max(x,a),Math.max(y,b)];
  if(drag.gray){grayCoords.forEach((input,i)=>input.value=Number(r[i].toFixed(4)));editGray();}else setROI(r);
}
el("stage").addEventListener("pointermove",updateDrag);
el("stage").addEventListener("pointerup",event=>{updateDrag(event);drag=null;});
el("stage").addEventListener("pointercancel",()=>{drag=null;});
function disableControls(disabled){coords.forEach(input=>input.disabled=disabled);el("gray").disabled=disabled;el("reset").disabled=disabled;el("manual-gray").disabled=disabled;grayCoords.forEach(input=>input.disabled=disabled||!el("manual-gray").checked);}
function swatch(id,value){const canvas=el(id),ctx=canvas.getContext("2d");ctx.clearRect(0,0,canvas.width,canvas.height);if(value&&/^#[0-9a-f]{6}$/i.test(value.hex)){ctx.fillStyle=value.hex;ctx.fillRect(0,0,canvas.width,canvas.height);}}
function metric(name,value){const row=document.createElement("div"),dt=document.createElement("dt"),dd=document.createElement("dd");dt.textContent=name;dd.textContent=value;row.append(dt,dd);el("metrics").append(row);}
function percent(value){return Number.isFinite(value)?value.toFixed(2)+"%":"Unavailable";}
function intervalText(value){return value&&Number.isFinite(value.lower_pct)&&Number.isFinite(value.upper_pct)?percent(value.lower_pct)+" – "+percent(value.upper_pct):"Unavailable";}
function intervalPlot(point,interval){
  const canvas=el("soc-interval-plot"),ctx=canvas.getContext("2d");
  ctx.clearRect(0,0,canvas.width,canvas.height);canvas.hidden=true;
  if(!Number.isFinite(point)||!interval||!Number.isFinite(interval.lower_pct)||!Number.isFinite(interval.upper_pct))return;
  canvas.hidden=false;
  const max=Math.min(100,Math.max(5,Math.ceil(Math.max(point,interval.upper_pct)/5)*5));
  const pad=30,w=canvas.width-2*pad,x=v=>pad+w*Math.max(0,Math.min(max,v))/max;
  ctx.fillStyle="#e1e9e3";ctx.fillRect(pad,24,w,16);
  ctx.fillStyle="#709b82";ctx.fillRect(x(interval.lower_pct),24,Math.max(1,x(interval.upper_pct)-x(interval.lower_pct)),16);
  ctx.fillStyle="#24352e";ctx.fillRect(x(point)-2,16,4,32);
  ctx.font="20px system-ui";ctx.textAlign="center";
  for(let i=0;i<=4;i++){const tick=max*i/4;ctx.fillText(Number(tick.toFixed(1))+"%",x(tick),70);}
}
function renderCarbon(c){
  el("carbon-values").hidden=true;
  if(!c){
    el("carbon-status").textContent=carbonAvailability==="experimental"?"Not requested.":"Carbon estimation not available for this analysis. See model availability above.";
    return;
  }
  if(c.status!=="experimental"){
    el("carbon-status").textContent=reasonText(c.reason,"Carbon estimate unavailable. Colour analysis is shown independently.");
    return;
  }
  el("carbon-status").textContent="Experimental estimate — not a laboratory measurement";
  el("carbon-values").hidden=false;
  el("soc-value").textContent=percent(c.soc_pct);el("som-value").textContent=percent(c.som_pct);
  el("carbon-mode").textContent=(c.mode==="enhanced"?"Texture-enhanced model":"Image-only model")+" · Raw Lab · SOM factor "+String(c.som_factor);
  el("carbon-fallback").hidden=!c.fallback_reason||c.fallback_reason==="texture_not_provided";
  el("carbon-fallback").textContent=reasonText(c.fallback_reason,"Image-only fallback.");
  const standard=c.soc_intervals?.standard_90;
  el("soc-interval").textContent="SOC: "+intervalText(standard);
  el("som-interval").textContent="Derived SOM: "+intervalText(c.som_intervals?.standard_90);
  intervalPlot(c.soc_pct,standard);
  const domain=c.applicability;
  el("carbon-domain").textContent=domain?.outside?"Outside the model applicability domain — interpret with additional caution.":domain?.outside===false?"Within the tested colour applicability domain — this does not establish accuracy.":"Applicability unavailable.";
  el("carbon-domain").classList.toggle("domain-warning",domain?.outside!==false);
  const labels={
    experimental_not_lab_measurement:"Experimental model, not a laboratory measurement.",
    high_carbon_underestimation_possible:"Carbon-rich soils can be substantially underestimated, even when the colour is within the model domain.",
    marginal_intervals_not_individual_guarantees:"Nominal coverage is marginal; individual soils and texture groups may have lower coverage.",
    som_conversion_uncertainty_excluded:"SOM uses an approximate conversion factor; its uncertainty is not included in the interval.",
    som_conversion_exceeds_physical_range:"A derived SOM value or bound exceeded 100% and is unavailable, rather than silently clipped.",
    outside_applicability_domain:"The colour or texture-colour combination differs from the training reference domain.",
    elevated_predicted_soc_exploratory_warning:"Elevated predicted SOC; interpret with care. Low estimates can also conceal high actual SOC."
  };
  el("carbon-warnings").replaceChildren();
  for(const w of c.warnings||[]){
    const li=document.createElement("li");li.textContent=labels[w]||reasonText(w,"Additional model warning: "+String(w));el("carbon-warnings").append(li);
  }
  el("research-interval").textContent="Nominal 95% SOC: "+intervalText(c.soc_intervals?.research_95_upper);
  el("research-som-interval").textContent="Derived SOM: "+intervalText(c.som_intervals?.research_95_upper);
  el("carbon-provenance").textContent=JSON.stringify({release_id:c.release_id,mode:c.mode,feature_source:c.feature_source,requested_texture:c.requested_texture,fallback_reason:c.fallback_reason,unit:c.unit,independent_validation:c.independent_validation,applicability:c.applicability,interval_methods:{standard_90:standard?.method,research_95_upper:c.soc_intervals?.research_95_upper?.method}},null,2);
}
function render(r){
  result=r; el("placeholder").hidden=true;el("results").hidden=false;
  el("status").textContent=({ok:"Analysis completed",review:"Review recommended",insufficient_soil_pixels:"Insufficient soil pixels"})[r.status]||r.status;
  swatch("extracted",r.swatches?.extracted); swatch("matched",r.swatches?.munsell);
  el("lab").textContent=r.lab?"L* "+r.lab[0].toFixed(2)+" · a* "+r.lab[1].toFixed(2)+" · b* "+r.lab[2].toFixed(2):"Unavailable";
  el("munsell").textContent=r.munsell||"No accepted match";
  el("swatch-note").textContent="Swatches are approximate sRGB display colours, not physical standards."+((r.swatches?.extracted?.gamut_clipped||r.swatches?.munsell?.gamut_clipped)?" One or more colours were clipped to the display gamut.":"");
  el("metrics").replaceChildren();
  metric("CIEDE2000 distance",r.delta_e_2000==null?"Unavailable":r.delta_e_2000.toFixed(2));
  metric("Selected pixels",r.selected_pixels+" / "+r.roi_pixel_count);
  metric("Selected fraction",(100*r.selected_fraction).toFixed(2)+"%");
  metric("Grey correction",r.gray_calibration.replaceAll("_"," "));
  if(r.gray_metrics){metric("Mean grey imbalance before",r.gray_metrics.mean_imbalance_before.toFixed(2));metric("Mean grey imbalance after",r.gray_metrics.mean_imbalance_after.toFixed(2));}
  if(r.gray_region){showGray(r.gray_region,r.image_width,r.image_height);metric("Grey region source",r.gray_region.source.replaceAll("_"," "));}
  el("gray-details").hidden=!r.gray_region?.patch_measurements;el("gray-report").textContent=(r.gray_region?.patch_measurements||[]).map(p=>p.scale_label+": "+[p.measured_R,p.measured_G,p.measured_B].map(v=>v.toFixed(1)).join(" / ")+" → "+[p.after_R,p.after_G,p.after_B].map(v=>v.toFixed(1)).join(" / ")+" (target "+p.target_gray.toFixed(1)+")").join("\n");
  metric("ICC handling",r.image_decoding.icc_status.replaceAll("_"," "));
  renderCarbon(r.carbon);
  el("warnings").replaceChildren();
  const labels={gray_calibration_failed:"Grey correction failed; uncorrected image used.",gray_region_not_accepted:"Grey region was not accepted; check all 11 patches and select manually if appropriate.",gray_imbalance_not_improved:"Grey imbalance did not improve.",insufficient_soil_pixels:"Insufficient selected soil pixels.",high_lightness_check_roi:"High lightness; check the selected region.",no_close_munsell_match:"No reference colour within the matching threshold."};
  (r.warnings.length?r.warnings:["none"]).forEach(w=>{const li=document.createElement("li");li.textContent=w==="none"?"No algorithm warnings. This does not establish measurement validity.":labels[w]||w;el("warnings").append(li);});
  el("provenance").textContent=JSON.stringify({method:r.method_version,reference_sha256:r.reference_sha256,requested_roi:r.requested_roi,gray_requested:r.gray_requested,gray_region:r.gray_region,image_decoding:r.image_decoding,scientific_status:r.scientific_status},null,2);
  const [x0,y0,x1,y1]=r.roi_pixels;
  if(r.image_width===el("preview").naturalWidth&&r.image_height===el("preview").naturalHeight)drawBox(el("used-box"),[x0/r.image_width,y0/r.image_height,x1/r.image_width,y1/r.image_height]);
}
el("analyze").addEventListener("click",async()=>{
  const region=roi();if(!ready||busy||!region)return;
  const id=generation,file=photo,gray=el("gray").checked;
  busy=true;disableControls(true);invalidate();sync();say("Analyzing photograph…");
  try{
    const params=new URLSearchParams({roi:region.join(","),gray:String(gray)});
    if(gray&&el("manual-gray").checked)params.set("gray_roi",roi(grayCoords).join(","));
    if(carbonAvailability==="experimental"&&el("carbon-request").checked){
      params.set("carbon","true");if(el("texture").value)params.set("texture",el("texture").value);
    }
    const response=await post("/api/v1/analyze?"+params,file);
    const r=await response.json();
    if(id!==generation)return;
    r.requested_roi=region;r.gray_requested=gray;r.carbon_requested=params.get("carbon")==="true";render(r);say("Analysis finished.");
  }catch(error){if(id===generation)say(error.message);}
  finally{if(id===generation){busy=false;disableControls(false);sync();}}
});
el("photo").addEventListener("change",()=>disableControls(false));
function download(text,type,name){const url=URL.createObjectURL(new Blob([text],{type}));const a=document.createElement("a");a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
el("json").addEventListener("click",()=>{if(result)download(JSON.stringify(result,null,2)+"\n","application/json","soilvision-result.json");});
function csvCell(value){let s=value==null?"":typeof value==="object"?JSON.stringify(value):String(value);if(typeof value==="string"&&/^[\s\uFEFF]*[=+@-]|^[\t\r\n]/.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"';}
el("csv").addEventListener("click",()=>{
  if(!result)return;
  const c=result.carbon;
  const r={...result,L:rval(0),a:rval(1),b:rval(2),carbon_status:c?.status??"not_requested",
    carbon_reason:c?.reason??null,carbon_release_id:c?.release_id??null,carbon_mode:c?.mode??null,
    carbon_texture:c?.requested_texture??null,carbon_fallback:c?.fallback_reason??null,
    soc_pct:c?.soc_pct??null,som_pct:c?.som_pct??null,som_factor:c?.som_factor??null,
    soc_90_lower_pct:c?.soc_intervals?.standard_90?.lower_pct??null,soc_90_upper_pct:c?.soc_intervals?.standard_90?.upper_pct??null,
    som_90_lower_pct:c?.som_intervals?.standard_90?.lower_pct??null,som_90_upper_pct:c?.som_intervals?.standard_90?.upper_pct??null,
    soc_95_lower_pct:c?.soc_intervals?.research_95_upper?.lower_pct??null,soc_95_upper_pct:c?.soc_intervals?.research_95_upper?.upper_pct??null,
    som_95_lower_pct:c?.som_intervals?.research_95_upper?.lower_pct??null,som_95_upper_pct:c?.som_intervals?.research_95_upper?.upper_pct??null,
    carbon_outside_domain:c?.applicability?.outside??null,carbon_independent_validation:c?.independent_validation??null};
  function rval(i){return result.lab?.[i]??null;}
  download(Object.keys(r).map(csvCell).join(",")+"\r\n"+Object.values(r).map(csvCell).join(",")+"\r\n","text/csv;charset=utf-8","soilvision-result.csv");
});
window.addEventListener("pagehide",revokePreview);
sync();discoverCarbon();
