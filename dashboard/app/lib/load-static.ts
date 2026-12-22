import { validReport, validPremiums, validMacro } from "./market";
import type { Report } from "./market";
import { validResearch } from "./research";

export async function loadStaticReport(): Promise<Report> {
  const read = async (file: string) => {
    const response = await fetch(`./data/${file}?t=${Date.now()}`, { cache: "no-store", signal: AbortSignal.timeout(12000) });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  };
  const [main, dca, premiums, macro, research] = await Promise.allSettled([read("latest.json"), read("nasdaq-dca.json"), read("etf-premiums.json"), read("macro-brief.json"), read("research.json")]);
  if (main.status === "rejected" || !validReport(main.value)) throw new Error("实时数据暂不可用");
  return {
    ...main.value, delivery_mode: "live", read_at: new Date().toISOString(),
    research: research.status === "fulfilled" && validResearch(research.value) ? research.value : null,
    dca: dca.status === "fulfilled" && dca.value?.twelve?.dimensions ? dca.value : null,
    premiums: premiums.status === "fulfilled" && validPremiums(premiums.value) ? premiums.value : null,
    macro_brief: macro.status === "fulfilled" && validMacro(macro.value) ? macro.value : null,
    module_errors: [dca.status === "rejected" ? "第三方定投评分读取失败" : "", premiums.status === "rejected" || !validPremiums(premiums.value) ? "IOPV溢价数据暂不可用，旧净值口径已停用" : ""].filter(Boolean),
  };
}
