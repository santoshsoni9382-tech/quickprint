const $=id=>document.getElementById(id);
let totalPages=0, jobId=null;
function msg(t,err=false){$("msg").textContent=t;$("msg").className=err?"error":"notice";}
$("pdf").addEventListener("change",async e=>{
 const f=e.target.files[0]; if(!f)return;
 if(f.size>25*1024*1024){msg("PDF 25 MB से छोटी होनी चाहिए।",true);return;}
 const fd=new FormData();fd.append("pdf",f);
 msg("PDF अपलोड हो रही है...");
 try{const r=await fetch("/api/upload",{method:"POST",body:fd});const d=await r.json();if(!r.ok)throw Error(d.error);
 totalPages=d.total_pages;$("fileinfo").textContent=`${d.filename} · कुल ${totalPages} पेज`;
 $("pagehelp").textContent=`पेज नंबर 1 से ${totalPages} तक। सभी पेज के लिए 1-${totalPages} लिखें।`;
 $("pages").value=`1-${totalPages}`;$("settings").hidden=false;msg("PDF सफलतापूर्वक अपलोड हो गई।");
 }catch(e){msg(e.message,true);}
});

async function createPrintJob() {
    try {
        const confirmBox = document.getElementById("confirm");
        const mobileBox = document.getElementById("mobile");
        const pagesBox = document.getElementById("pages");
        const copiesBox = document.getElementById("copies");
        const colorBox = document.getElementById("color");

        if (!confirmBox || !pagesBox || !copiesBox || !colorBox) {
            alert("Error: Required HTML elements are missing.");
            console.error("Check IDs: confirm, pages, copies, color");
            return;
        }

        if (!confirmBox.checked) {
            alert("Please confirm your print request");
            return;
        }

        const payload = {
            mobile: mobileBox ? mobileBox.value : "",
            pages: pagesBox.value,
            copies: copiesBox.value,
            color: colorBox.value
        };

        console.log("Sending print request:", payload);

        const response = await fetch("/api/print", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(payload)
        });

        const data = await response.json();

        if (!response.ok) {
            alert(data.error || "Print request failed.");
            console.error(data);
            return;
        }

        alert("Print Request Submitted! Job ID: " + data.job_id);
        console.log("Job ID:", data.job_id);

    } catch (error) {
        console.error("Print Error:", error);
        alert("Something went wrong. Check browser Console (F12).");
    }
}


async function pollStatus(){
 if(!jobId)return;
 try{const r=await fetch("/api/job/"+jobId);const d=await r.json();$("status").textContent="स्थिति: "+d.status+(d.error?" — "+d.error:"");
 if(d.status==="completed"||d.status==="failed")return;
 }catch(e){}
 setTimeout(pollStatus,4000);
}
