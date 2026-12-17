// Runs on a new account in the production browser journey. No course data leaves Chrome.
const assert = require("node:assert/strict");

module.exports = async function measureDashboard(context, base) {
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  await page.setViewportSize({width:375, height:812});
  await cdp.send("Network.enable");
  await cdp.send("Network.setCacheDisabled", {cacheDisabled:true});
  await cdp.send("Network.emulateNetworkConditions", {
    offline:false, latency:80, downloadThroughput:1250000, uploadThroughput:375000,
  });
  await cdp.send("Emulation.setCPUThrottlingRate", {rate: 3});
  await page.addInitScript(() => {
    window.layoutShift = 0;
    new PerformanceObserver(list => {
      for (const item of list.getEntries()) if (!item.hadRecentInput) window.layoutShift += item.value;
    }).observe({type:"layout-shift", buffered:true});
  });
  const runs = [];
  let bytes = 0;
  cdp.on("Network.loadingFinished", event => { bytes += event.encodedDataLength; });
  try {
    for (let i=0; i<3; i++) {
      bytes = 0;
      await page.goto(base + "/dashboard", {waitUntil:"domcontentloaded"});
      await page.getByText(/Try a sample/i).first().waitFor();
      const usefulMs = Math.round(await page.evaluate(() => performance.now()));
      await page.waitForLoadState("networkidle");
      const shift = await page.evaluate(() => window.layoutShift);
      const transferred = bytes;
      const start = performance.now();
      await page.getByRole("button", {name:"Open navigation menu"}).click();
      await page.getByRole("dialog", {name:"Mobile navigation"}).waitFor();
      runs.push({usefulMs, menuMs:Math.round(performance.now()-start), bytes:transferred, shift});
    }
    const medians = Object.fromEntries(Object.keys(runs[0]).map(metric =>
      [metric, runs.map(run => run[metric]).sort((a,b) => a-b)[1]]
    ));
    console.log("Mobile dashboard medians", JSON.stringify(medians));
    for (const [metric,budget] of Object.entries({usefulMs:6000, menuMs:1000, bytes:1100000, shift:0.20})) {
      assert(medians[metric] <= budget, `Dashboard ${metric} exceeds ${budget}`);
    }
  } finally {
    await page.close();
  }
};
