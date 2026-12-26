(async()=>{
  const report=value=>window.webkit.messageHandlers.test.postMessage(value);
  const check=(ok,why)=>{if(!ok) throw Error(why)};
  const wait=()=>new Promise(resolve=>setTimeout(resolve,80));
  try {
    document.getElementById("prompt").value="How can AI agents improve cloud security with least-privilege identity and audit?";
    await analyze();
    await approveExpand();
    for(const [width,height] of [[1024,662],[1440,900],[1200,720],[860,640],[768,960],[390,844],[320,640]]){
      report([width,height]);
      for(let i=0;i<10 && (innerWidth!==width||innerHeight!==height);i++)await wait();
      await wait();
      check(innerWidth===width && innerHeight===height,"size "+innerWidth+"x"+innerHeight);
      const rect=el=>el.getBoundingClientRect();
      const map=rect(document.getElementById("map"));
      const hub=rect(document.getElementById("hub"));
      const buttons=[...document.querySelectorAll(".node")];
      const boxes=buttons.map(rect);
      report([width,height].join("x")+" map "+[map.x,map.y,map.width,map.height].map(Math.round).join(",")+" nodes "+buttons.length);
      check(buttons.length===10,"node count");
      check(document.documentElement.scrollWidth<=width,"horizontal overflow");
      check(Math.abs(hub.left+hub.right-map.left-map.right)<2,"off center");
      check(map.width>width*0.48 && map.left<width*0.3,"map squeezed");
      if(width>560){
        check(Math.abs(hub.top+hub.bottom-map.top-map.bottom)<2,"off center vertically");
        check(document.querySelectorAll("svg line").length===10,"missing lines");
        check(map.bottom<=height,"map cropped");
      }
      for(const [i,button] of buttons.entries()){
        const b=boxes[i];
        check(parseFloat(getComputedStyle(button).fontSize)>=14,"small type");
        check(button.scrollHeight<=button.clientHeight+1 && button.scrollWidth<=button.clientWidth+1,"clipped label");
        check(b.left>=map.left-1 && b.right<=map.right+1 && b.bottom<=map.bottom+1,"outside map");
        for(const other of [hub,...boxes.slice(i+1)])
          check(b.right<=other.left||b.left>=other.right||b.bottom<=other.top||b.top>=other.bottom,"overlap");
      }
      buttons[1].click();
      check(buttons[1].getAttribute("aria-pressed")==="true" && document.querySelector("#detail .outcome"),"details");
    }
    const previous=GRAPH.id;
    await doPursue(lastNode.id);
    check(GRAPH.parent_graph_id===previous,"pursue");
    await doUndo();
    check(GRAPH.id===previous,"undo");
    for(const [prompt,heading] of [["Cloud security approval","Tied leads"],
      ["Auditorium seating arrangements","No clear match"],["Reduce prompt injection in RAG pipelines","Ranked hypotheses"]]){
      document.getElementById("prompt").value=prompt;
      await analyze();
      await approveExpand();
      check(document.getElementById("ranking").textContent===heading,heading);
      if(heading==="No clear match")check(!document.querySelector(".node[aria-pressed=true]"),"false winner");
      if(heading==="Ranked hypotheses"){
        const text=document.getElementById("detail").textContent;
        check(text.includes("Seeded example") && text.includes("Isolate retrieved text"),"missing basis");
        await doPrune(lastNode.id);
        check(document.querySelectorAll(".node").length===9,"prune");
      }
    }
    report("pass");
  } catch(error){report("FAIL "+error+" "+error.stack)}
})();
void 0
