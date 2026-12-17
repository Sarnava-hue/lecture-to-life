// Run against an isolated local stack with Playwright Core and Chrome.
const assert = require("node:assert/strict");
const { chromium } = require("playwright-core");

(async () => {
  const base = process.env.STUDY_TEST_URL || "http://127.0.0.1:18762";
  assert(["127.0.0.1", "localhost"].includes(new URL(base).hostname));
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  const context = await browser.newContext({ viewport: { width: 1366, height: 850 } });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", err => errors.push(err.message));
  page.on("response", res => {
    if (res.status() >= 400 && res.url().includes("/api/v1/")) {
      errors.push(res.status() + " " + new URL(res.url()).pathname);
    }
  });
  const button = name => page.getByRole("button", { name, exact: typeof name === "string" }).first();
  const go = path => page.goto(base + path, { waitUntil: "domcontentloaded" });
  const jobs = [];
  const processUpload = async (format, ready) => {
    const start = performance.now();
    await button("Start Processing").click();
    await ready.waitFor({timeout:60000});
    jobs.push({format, ms:Math.round(performance.now()-start)});
  };
  page.setDefaultTimeout(15000);
  try {
    await go("/register");
    await page.waitForLoadState("networkidle");
    const credentials = ["Course Tester", "synthetic" + Date.now() + "@example.com", "StudyExample123", "StudyExample123"];
    for (const [idx, value] of credentials.entries()) await page.locator("form input").nth(idx).fill(value);
    await page.locator("form button[type=submit]").click();
    await page.waitForURL("**/dashboard");
    await page.getByText(/Try a sample/i).first().waitFor();
    await page.reload();
    await page.getByText(/Try a sample/i).first().waitFor();
    assert.equal(await page.evaluate(() => Object.keys(localStorage).some(k => k.includes("token"))), false);
    console.log("Registration and reload passed");
    if (process.env.STUDY_PERF) await require("./study-performance.cjs")(page.context(), base);
    await go("/lectures/upload");
    await page.locator("input[type=file]").setInputFiles({
      name: "The Water Cycle.txt", mimeType: "text/plain",
      buffer: Buffer.from("Evaporation transfers water from the ocean to the atmosphere.\n\nCondensation forms droplets in the atmosphere.\n\nPrecipitation returns water to the ground.\n\nThe ocean receives water from streams.")
    });
    const readyJob = process.env.STUDY_EXPECT_WORKER
      ? page.waitForResponse(async res => {
          if (!res.ok() || !/\/lectures\/\d+\/status$/.test(res.url())) return false;
          const job = await res.json();
          return job.status === "ready" && job.queue_backend === process.env.STUDY_EXPECT_WORKER;
        }, { timeout: 60000 })
      : Promise.resolve();
    await processUpload("txt", page.getByText("Open study session").first());
    await readyJob;
    await page.getByText("Open study session").first().click({timeout: 60000});
    await page.locator("#summary-level").selectOption("Advanced");
    const id = new URL(page.url()).pathname.split("/").pop();
    await go("/notes");
    await button("Edit Note").click();
    await page.locator("#edit-note-markdown").fill("Recall 4πr² and evaporation");
    await button("Save Changes").click();
    await button("Undo last edit").click();
    await button("Undo last edit").waitFor({state: "hidden"});
    await button("Edit Note").click();
    assert.equal(await page.locator("#edit-note-markdown").inputValue(), "");
    await page.locator("#edit-note-markdown").fill("Recall 4πr² and evaporation");
    await button("Save Changes").click();
    await button("Undo last edit").waitFor();
    await page.reload();
    await page.getByText(/Recall 4πr²/).first().waitFor();
    await button("Preview saved text").click();
    const preview = page.locator("pre").filter({hasText:"## Summary"}).first();
    await preview.waitFor();
    assert(!(await preview.innerText()).includes("Recall 4πr²"));
    await page.getByLabel(/Include personal notes/).check();
    await button("Preview saved text").click();
    await page.locator("pre").filter({hasText:"Recall 4πr²"}).first().waitFor();
    console.log("Upload, persistent notes and selective exports passed");
    await go("/tutor?lectureId=" + id);
    await page.locator("textarea").fill("What is evaporation?");
    await button("Send message").click();
    await page.locator('a[href*="#source-"]').first().click();
    await page.waitForURL(/#source-/);
    const ref = new URL(page.url()).hash;
    await page.locator(ref).waitFor();
    assert.match(await page.locator(ref).innerText(), /Evaporation/);
    console.log("Grounded tutor link passed");
    await go("/quizzes");
    await button("Exam Mode").click();
    await button(/^A\s/).click();
    const save = page.waitForResponse(r => r.request().method() === "PATCH" && r.url().includes("/runs/") && r.ok());
    await button(/^B\s/).click();
    await save;
    await page.waitForTimeout(500);
    await page.reload();
    await button(/Save & Next|Submit Exam/).waitFor();
    assert(await button(/Save & Next|Submit Exam/).isEnabled());
    for (let i = 0; i < 20; i++) {
      await button(/^A\s/).click();
      if (await button("Submit Exam").isVisible()) {
        await button("Submit Exam").click();
        break;
      }
      await button("Save & Next").click();
    }
    await page.getByText("Answer Breakdown").waitFor();
    console.log("Resume and submission passed");
    await go("/flashcards?lectureId=" + id);
    await button("Reveal Answer").waitFor();
    await page.keyboard.press("Space");
    const rated = page.waitForResponse(r => r.url().endsWith("/review") && r.ok());
    await button(/3\. Good/).waitFor();
    await page.keyboard.press("3");
    const firstReview = await rated;
    const api = new URL(firstReview.url()).origin + "/api/v1";
    await button("Reveal Answer").waitFor();
    await page.getByLabel("Queue offline ratings on this device").check();
    await page.context().setOffline(true);
    await button("Reveal Answer").click();
    await button(/2\. Hard/).click();
    await button("Sync 1 pending").waitFor();
    await button("Reveal Answer").click();
    await button(/4\. Easy/).click();
    await button("Sync 2 pending").waitFor();
    const replayed = page.waitForResponse(r => r.url().endsWith("/review") && r.ok());
    await page.context().setOffline(false);
    await replayed;
    await button("Sync 2 pending").waitFor({state:"hidden"});
    await page.getByText("Review history across devices").click();
    await page.getByText(/ · hard · /).first().waitFor();
    const secondSession = await browser.newContext();
    const login = await secondSession.request.post(api + "/auth/login", {
      data:{email:credentials[1], password:credentials[2]},
    });
    assert(login.ok());
    const history = await secondSession.request.get(api + "/flashcards/reviews/history", {
      headers:{Authorization:"Bearer " + (await login.json()).access_token},
    });
    assert(history.ok());
    const events = (await history.json()).items;
    assert.deepEqual(events.map(event => event.rating), ["easy","hard","good"]);
    assert.equal(new Set(events.map(event => event.cardId)).size, 3);
    await secondSession.close();
    console.log("Offline replay synced exactly once to a second signed-in session");
    await button("Organize cards").click();
    await button("Select all").click();
    await page.getByLabel("Destination deck").fill("Rainfall revision");
    await button("Move selected").click();
    await page.getByRole("dialog").waitFor({state:"hidden"});
    assert.equal(await page.getByLabel("Named deck").inputValue(), "Rainfall revision");
    await page.reload();
    await page.getByLabel("Named deck").selectOption({label:"Rainfall revision"});
    await button("Reveal Answer").waitFor();
    console.log("Deck change persisted after reload");
    await go("/lectures/" + id);
    await page.getByText(/Share selected passages/).click();
    await page.getByLabel("Include the lecture summary").check();
    await button("Preview shared reading").click();
    await button("Create read-only link").click();
    const publicUrl = await page.locator("input[readonly]").first().inputValue();
    assert(publicUrl.startsWith(base + "/shared#"));
    const reader = await browser.newPage();
    await reader.goto(publicUrl);
    await reader.getByRole("heading", {name:"Summary"}).waitFor();
    assert(!(await reader.locator("body").innerText()).includes("Recall 4πr²"));
    const revoked = page.waitForResponse(r=>r.url().includes("/shares/") && r.request().method()==="DELETE" && r.ok());
    await button(/Revoke link/).click();
    await revoked;
    await reader.reload();
    await reader.getByText(/Reading unavailable/).waitFor();
    await reader.close();
    console.log("Anonymous reading and owner revocation passed");
    const rerun = page.waitForResponse(r => r.url().endsWith("/reprocess") && r.ok());
    const reloaded = page.waitForResponse(async res =>
      res.request().method()==="GET" && res.url().endsWith("/lectures/"+id) && res.ok() && (await res.json()).status==="ready",
      {timeout:60000});
    await button("Reprocess").click();
    await rerun;
    await reloaded;
    await button("Publish selected changes").click({timeout:60000});
    await button("Publish selected changes").waitFor({state:"hidden"});
    await page.locator("#summary-level").waitFor({timeout: 60000});
    await page.getByText("Compare previous versions").click();
    await button("Use earlier text in draft").waitFor();
    await go("/notes");
    await page.getByText(/Recall 4πr²/).first().waitFor();
    console.log("Card review and preservation after reprocessing passed");
    await go("/progress");
    await page.getByText("Recall after a day").waitFor();
    await page.getByLabel("Quiz trend difficulty").selectOption({index:1});
    await page.getByLabel("First counted attempt per quiz").check();
    await page.getByText("Read chart values").click();
    await page.getByText(/Attempt 1 .*First/).waitFor();
    await go("/settings");
    await page.getByRole("tab", {name: /security & sessions/i}).click();
    const download = page.waitForEvent("download");
    await button("Download private ZIP").click();
    const archive = await download;
    assert.equal(await archive.failure(), null);
    assert.match(archive.suggestedFilename(), /\.zip$/);
    console.log("Study archive download passed");
    await page.setViewportSize({width: 375, height: 812});
    const barriers = [];
    for (const route of ["/dashboard", "/flashcards", "/tutor", "/notes", "/planner", "/progress"]) {
      await go(route);
      await page.locator("main h1").first().waitFor();
      await page.waitForTimeout(400);
      const width = await page.evaluate(() => document.documentElement.scrollWidth);
      assert(width <= 375, route + " overflows at " + width);
      if (route === "/dashboard") {
        const trigger = button("Open navigation menu");
        await trigger.focus();
        await page.keyboard.press("Enter");
        await page.getByRole("dialog",{name:"Mobile navigation"}).waitFor();
        await page.keyboard.press("Tab");
        await page.keyboard.press("Escape");
        await page.getByRole("dialog",{name:"Mobile navigation"}).waitFor({state:"hidden"});
        assert(await trigger.evaluate(node => node === document.activeElement));
      }
      if(process.env.STUDY_A11Y) {
        await page.addScriptTag({path:require.resolve("axe-core/axe.min.js")});
        for(const dark of [false,true]){
          await page.evaluate(dark=>document.documentElement.classList.toggle("dark", dark),dark);
          await page.waitForTimeout(300);
          const problems=await page.evaluate(async()=>{
            const result=await window.axe.run(document,{runOnly:{type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa"]}});
            return result.violations.map(issue=>[issue.id,issue.nodes.length,issue.nodes.map(n=>[n.target.join(" ").slice(-90),n.failureSummary?.slice(-185)])]);
          });
          if(problems.length) barriers.push({route,dark,problems});
        }
      }
    }
    if(barriers.length) console.log(JSON.stringify(barriers));
    assert.equal(barriers.length, 0);
    await go("/materials");
    await button("Subjects, Courses & Folders").click();
    for (const label of ["Rivers", "Geography"]) {
      await page.getByLabel("Subject name").fill(label);
      await button("Add subject").click();
      await button(label).waitFor();
    }
    await button("Rivers").click();
    await page.getByLabel("Merge subject into").selectOption({label:"Merge into Geography"});
    page.once("dialog", dialog => dialog.accept());
    const merged = page.waitForResponse(r => r.url().endsWith("/merge") && r.status() === 204);
    await button("Merge subjects").click();
    await merged;
    await button("Rivers").waitFor({state:"hidden"});
    const folderName = page.getByLabel("Folder name");
    await folderName.fill("Science");
    await button("Add folder").click();
    await button("Science").waitFor();
    await page.getByLabel("Parent folder").selectOption({label:"Science"});
    await folderName.fill("Week one");
    await button("Add folder").click();
    await button("Science / Week one").waitFor();
    await page.keyboard.press("Escape");
    await button("Select all").click();
    await page.getByLabel("Destination folder").selectOption({label:"Science / Week one"});
    await button("Move selected").click();
    await page.getByText("Updated 1 material.").waitFor();
    await button("Select all").click();
    page.once("dialog", dialog => dialog.accept());
    await button("Archive selected").click();
    await page.getByText("No study materials found").waitFor();
    await button("View archive").click();
    await button("Select all").click();
    await button("Restore selected").click();
    await page.getByText("No study materials found").waitFor();
    await button("Back to active files").click();
    console.log("Nested folder, batch move, archive and restore passed");
    await button("Delete").click();
    const removed = page.waitForResponse(r => r.request().method() === "DELETE" &&
      r.url().endsWith("/lectures/" + id) && r.status() === 204);
    await page.getByRole("dialog").getByRole("button", {name: "Delete", exact: true}).click();
    await removed;
    console.log("Synthetic material deletion passed");
    await page.setViewportSize({width: 1000, height: 820});
    await go("/lectures/upload");
    const png = await page.evaluate(() => {
      const canvas = document.createElement("canvas");
      canvas.width = 480;
      canvas.height = 270;
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "white";
      ctx.fillRect(0, 0, 480, 270);
      ctx.fillStyle = "navy";
      ctx.fillRect(120, 60, 240, 150);
      return canvas.toDataURL().split(",")[1];
    });
    await page.locator("input[type=file]").setInputFiles({
      name: "Shape.png", mimeType: "image/png", buffer: Buffer.from(png, "base64"),
    });
    const uploaded = page.waitForResponse(r => r.url().endsWith("/lectures/upload") && r.status() === 201);
    await processUpload("png-unreadable", button("Retry"));
    const imageId = (await (await uploaded).json()).lecture_id;
    await page.getByRole("link", {name: "Open lecture or provide a transcript"}).click();
    await page.waitForURL("**/lectures/" + imageId);
    await page.getByText(/Supply a transcript/).click();
    await page.getByLabel("Corrected lecture transcript").fill("A rectangle has four right angles and two pairs of parallel sides.");
    await button("Process transcript").click();
    await page.locator("#summary-level").waitFor({timeout: 60000});
    await button("Preview").click();
    await button("Add practice label").click();
    await page.getByLabel("Text prompt").fill("What is the shape?");
    await page.getByLabel("Hidden answer").fill("Rectangle");
    await button("Save label").click();
    await button("Reveal 1").waitFor();
    await page.reload();
    await button("Preview").click();
    await button("Reveal 1").click();
    await page.getByText("Rectangle", {exact:true}).first().waitFor();
    await button("Hide 1").click();
    await page.getByLabel("Your answer for label 1").fill("rectangle");
    await button("Check 1").click();
    await page.getByText("Correct. Rectangle").waitFor();
    console.log("Recovery from unreadable image, transcript and saved diagram practice passed");
    const fixture = await browser.newPage();
    await fixture.setContent(`
      <section style="break-after:page">Evaporation transfers water from a lake to the atmosphere.</section>
      <section>Infiltration carries water from the surface into the soil.</section>
    `);
    const pdf = await fixture.pdf({format:"A4"});
    await fixture.close();
    await go("/lectures/upload");
    await page.locator("input[type=file]").setInputFiles({
      name:"Water cycle diagrams.pdf", mimeType:"application/pdf", buffer:pdf,
    });
    await processUpload("pdf", page.getByText("Open study session").first());
    await page.getByText("Open study session").first().click({timeout:60000});
    await button("Preview").click();
    await button("Practice diagrams").click();
    const panel = page.getByLabel("Practice page or figure");
    await panel.selectOption("1");
    await button("Add practice label").click();
    await page.getByLabel("Text prompt").fill("How does water enter soil?");
    await page.getByLabel("Hidden answer").fill("Infiltration");
    await button("Save label").click();
    await button("Reveal 1").waitFor();
    await panel.selectOption("0");
    await button("Add practice label").waitFor();
    assert.equal(await button("Reveal 1").count(), 0);
    await page.reload();
    await button("Preview").click();
    await button("Practice diagrams").click();
    await button("Reveal 1").click();
    await page.getByText("Infiltration",{exact:true}).first().waitFor();
    assert.equal(await panel.inputValue(), "1");
    console.log("PDF masks stayed on the right page after switching pages and reloading");
    // A six-second silent PCM recording keeps this check independent of transcription services.
    const samples = 8000 * 6;
    const wave = Buffer.alloc(44 + samples * 2);
    wave.write("RIFF");
    wave.writeUInt32LE(wave.length - 8, 4);
    wave.write("WAVEfmt ", 8);
    wave.writeUInt32LE(16, 16);
    wave.writeUInt16LE(1, 20);
    wave.writeUInt16LE(1, 22);
    wave.writeUInt32LE(8000, 24);
    wave.writeUInt32LE(16000, 28);
    wave.writeUInt16LE(2, 32);
    wave.writeUInt16LE(16, 34);
    wave.write("data", 36);
    wave.writeUInt32LE(samples * 2, 40);
    await go("/lectures/upload");
    await page.locator("input[type=file]").setInputFiles({name:"Rain.wav", mimeType:"audio/wav", buffer:wave});
    await page.getByLabel("Attach transcript to Rain.wav").setInputFiles(
      require("node:path").join(__dirname,"../examples/water-cycle/rain.vtt")
    );
    await processUpload("wav-vtt", page.getByText("Open study session").first());
    console.log("Upload to visible result", JSON.stringify(jobs));
    await page.getByText("Open study session").first().click({timeout:60000});
    await page.getByText(/Edit your supplied transcript/).click();
    await page.getByLabel("Import captions").setInputFiles(
      require("node:path").join(__dirname,"../examples/water-cycle/rain.vtt")
    );
    await page.waitForFunction(() => document.querySelector("textarea[name=transcript]")?.value.includes("00:02.250"));
    const corrected = page.waitForResponse(r => r.url().endsWith("/reprocess") && r.ok());
    await button("Process transcript").click();
    await corrected;
    await button("Publish selected changes").click({timeout:60000});
    await button("Publish selected changes").waitFor({state:"hidden"});
    await page.locator("#summary-level").waitFor({timeout:60000});
    await page.reload();
    await page.getByRole("tab", {name:/Transcript/}).click();
    await button(/Jump to 00:02.250/).click();
    await page.waitForFunction(() => Math.abs(document.querySelector("audio")?.currentTime - 2.25) < 0.05);
    console.log("Caption import and authenticated audio seek passed");
    assert.deepEqual(errors, []);
    console.log("Mobile width and browser error checks passed");
  } catch (error) {
    console.error(page.url(), errors, (await page.locator("body").innerText()).slice(-800));
    throw error;
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
