from __future__ import annotations
import argparse, json, os
from datetime import datetime, timezone
from pathlib import Path

KPI_OWNER_BY_ID = {
    "qualified_opportunities": "strategy",
    "verified_supplier_quotes": "procurement",
    "confirmed_buyer_demand": "sales",
    "orders_confirmed": "sales",
    "revenue_realized": "cfo",
    "gross_margin_realized": "cfo",
    "cash_balance": "cfo",
    "inventory_turnover": "warehouse_logistics",
    "return_rate": "operations",
    "on_time_delivery_rate": "warehouse_logistics",
    "evidence_completeness": "quality_risk",
    "manager_report_acceptance": "operations",
}


def extract_manager_kpi_records(manager: str, source: dict) -> list[dict]:
    """Pass through only explicit, manager-owned KPI records; never derive metrics."""
    raw = source.get("kpi_records")
    if raw is None:
        payload = source.get("payload", {})
        raw = payload.get("kpi_records", []) if isinstance(payload, dict) else []
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        raise ValueError("kpi_records must be an array")
    if raw and source.get("demo_mode") is True:
        raise ValueError("demo/synthetic source reports cannot submit KPI actuals")
    mission_id = source.get("mission_id")
    if not isinstance(mission_id, str) or not mission_id.strip():
        raise ValueError("mission_id is required for KPI records")
    accepted = []
    required_text = (
        "record_id", "mission_id", "kpi_id", "kind", "unit",
        "period_start", "period_end", "observed_at",
    )
    for index, record in enumerate(raw):
        if not isinstance(record, dict):
            raise ValueError(f"kpi_records[{index}] must be an object")
        if any(not isinstance(record.get(field), str) or not record[field].strip()
               for field in required_text):
            raise ValueError(f"kpi_records[{index}] has missing/invalid required text fields")
        if record["mission_id"] != mission_id:
            raise ValueError(f"kpi_records[{index}] mission_id mismatch")
        if KPI_OWNER_BY_ID.get(record["kpi_id"]) != manager:
            raise ValueError(f"kpi_records[{index}] KPI is not owned by manager {manager}")
        if "value" not in record:
            raise ValueError(f"kpi_records[{index}].value is required")
        source_ids = record.get("source_ids")
        if not isinstance(source_ids, list) or not source_ids or any(
            not isinstance(item, str) or not item.strip() for item in source_ids
        ):
            raise ValueError(f"kpi_records[{index}].source_ids must be a non-empty string array")
        source_record_ids = record.get("source_record_ids", [])
        if not isinstance(source_record_ids, list) or any(
            not isinstance(item, str) or not item.strip() for item in source_record_ids
        ):
            raise ValueError(f"kpi_records[{index}].source_record_ids must be a string array")
        if record.get("currency") is not None and not isinstance(record["currency"], str):
            raise ValueError(f"kpi_records[{index}].currency must be text")
        accepted.append(dict(record))
    return accepted


def analyze(manager: str, source: dict) -> dict:
    if not isinstance(source, dict): raise ValueError("source report must be a JSON object")
    mission_id = source.get("mission_id")
    if not isinstance(mission_id, str) or not mission_id.startswith("MISSION-") or not mission_id[8:].isdigit(): raise ValueError("invalid mission_id")
    expected_mission_id = os.environ.get("MISSION_ID")
    if expected_mission_id and mission_id != expected_mission_id: raise ValueError("unexpected mission_id")
    if source.get("manager_id") != manager: raise ValueError("manager identity mismatch")
    if source.get("demo_mode") is True: raise ValueError("demo/synthetic source reports are not accepted")
    evidence = source.get("evidence", [])
    if not isinstance(evidence, list): raise ValueError("evidence must be an array")
    observed = [x for x in evidence if isinstance(x, dict) and isinstance(x.get("source"), str) and x.get("source") and x.get("captured_at") and (x.get("evidence_status") in {"observed", "independently_validated", "formal_quote", "transaction_confirmed"} or x.get("verified") is True) and x.get("mode") not in {"demo", "synthetic"}]
    verified = [x for x in observed if x.get("verified") is True]
    findings = source.get("findings", {})
    if not isinstance(findings, dict): findings = {"source_findings": findings}
    missing = list(source.get("missing_inputs", []))
    if not all(isinstance(x, str) for x in missing): raise ValueError("missing_inputs must contain strings")
    outputs, next_actions, risks = {}, [], []
    if manager == "strategy":
        skus = findings.get("candidate_skus", [])
        outputs = {"target_segment": findings.get("recommended_segment"), "candidate_skus": skus if isinstance(skus, list) else [], "candidate_sku_count": len(skus) if isinstance(skus, list) else None, "source_recommendation": findings.get("decision"), "purchase_gate": "HOLD_PURCHASE", "decision_readiness": "not_ready_without_buyer_demand_quotes_and_unit_economics"}
        next_actions = ["اعتبارسنجی تقاضای خریدار", "دریافت پیش‌فاکتورهای هم‌مشخصات", "محاسبه اقتصاد واحد پیش از هر خرید"]
        risks = ["تمرکز روی SKU بدون تقاضای تأییدشده", "مقایسه قیمت‌های غیرهم‌مشخصات"]
    elif manager == "planning":
        outputs = {"planning_horizon_days": findings.get("planning_horizon_days"), "workstreams_reported": findings.get("planned_workstreams"), "calendar_schedule_generated": False, "dependency_data_available": False, "recommended_sequence": ["تکمیل شواهد و داده‌های واقعی", "اعتبارسنجی خریدار و تأمین‌کننده", "محاسبه اقتصاد واحد", "تصمیم مدیریتی و سپس برنامه اجرا"]}
        next_actions = ["تعیین مسئول و ظرفیت واقعی هر کار", "ثبت وابستگی‌ها و موعدهای تأییدشده"]
        risks = ["زمان‌بندی تقویمی بدون ظرفیت و مالک کار قابل اتکا نیست"]
        if "confirmed_manager_capacity" not in missing: missing.append("confirmed_manager_capacity")
    elif manager == "marketing":
        outputs = {"target_segment": findings.get("target_segment"), "value_proposition_drafted": findings.get("value_proposition_drafted") is True, "offer_options_drafted": findings.get("offer_options_drafted"), "campaign_published": findings.get("advertising_published") is True, "campaign_authorized": False, "conversion_metrics_available": False}
        next_actions = ["تأیید نیاز واقعی مشتری", "آزمون نمونه محصول با اجازه مدیرعامل", "محاسبه حاشیه سود قبل از هر پیشنهاد قیمت"]
        risks = ["اجرای تبلیغ پیش از اثبات تقاضا و اقتصاد واحد", "تلقی پیشنهادهای تدوین‌شده به‌عنوان کمپین اجراشده"]
    elif manager == "operations":
        outputs = {"proposed_process_steps": findings.get("proposed_process_steps"), "process_executed": False, "sla_defined": False, "process_owners_named": False, "supplier_handoff_confirmed": False, "delivery_costs_verified": False}
        next_actions = ["تعیین مالک هر مرحله", "دریافت زمان تحویل و تعهد تأمین‌کننده", "ثبت هزینه‌های واقعی ارسال و تحویل"]
        risks = ["فرایند پیشنهادی هنوز فرایند عملیاتی آزموده‌شده نیست"]
    elif manager == "quality_risk":
        outputs = {"risk_categories_reviewed": findings.get("risk_categories_reviewed"), "numeric_probability_impact_assigned": findings.get("numeric_probability_impact_assigned") is True, "release_gate": findings.get("release_gate") or "HOLD_PURCHASE", "purchase_release": False, "required_release_evidence": ["نمونه و آزمون کیفیت", "پیش‌فاکتور رسمی", "مدرک هزینه حمل", "تأیید مالک ریسک"]}
        next_actions = ["تعریف معیار پذیرش کیفیت برای عرض، طول، ضخامت و وزن", "ثبت احتمال و اثر ریسک فقط پس از دریافت داده", "بازبینی مجدد دروازه خرید"]
        risks = ["کیفیت محصول بدون نمونه و معیار آزمون قابل تأیید نیست", "ریسک‌های فاقد احتمال/اثر عددی نباید امتیاز ساختگی بگیرند"]
    elif manager == "crm":
        leads = findings.get("public_leads_registered", 0); verified_customers = findings.get("verified_customers", 0)
        outputs = {"public_leads_registered": leads, "verified_customers": verified_customers, "contacted": findings.get("contacted", 0), "consent_obtained": findings.get("consent_obtained", 0), "conversion_rate": None if not leads else verified_customers / leads, "contact_performed": False, "lead_status": "unverified_public_prospects"}
        next_actions = ["تکمیل هویت و اطلاعات عمومی سرنخ‌ها", "ثبت نیاز و حجم مصرف فقط پس از تأیید خریدار", "اخذ مجوز انسانی پیش از تماس"]
        risks = ["فهرست عمومی به‌تنهایی مشتری تأییدشده نیست", "تماس بدون رضایت/مجوز ممنوع است"]
    elif manager == "warehouse_logistics":
        outputs = {"inventory_snapshot_available": False, "warehouse_capacity_known": False, "freight_quotes_available": False, "logistics_cost_calculated": findings.get("logistics_cost_calculated") is True, "delivery_options": findings.get("delivery_options"), "replenishment_quantity_calculated": False}
        next_actions = ["ثبت موجودی و ظرفیت واقعی انبار", "دریافت مبدأ، مقصد، وزن و ابعاد کارتن", "اخذ نرخ حمل معتبر پیش از محاسبه بهای تمام‌شده"]
        risks = ["هزینه حمل و نیاز موجودی بدون داده فیزیکی قابل محاسبه نیست"]
    else: raise ValueError(f"unsupported manager: {manager}")
    missing = list(dict.fromkeys(missing))
    status = "needs_real_data" if missing else ("partial_needs_validation" if verified else "blocked")
    return {"schema_version":"meverd.manager-report.v1","mission_id":source["mission_id"],"task_id":source.get("task_id",source["mission_id"] + "-" + manager.upper()),"manager_id":manager,"status":status,"execution_mode":"specialist_analysis","manager_workflow_executed":True,"analysis_performed":True,"execution_performed":False,"demo_mode":False,"generated_at":datetime.now(timezone.utc).isoformat(),"run_id":os.environ.get("RUN_ID"),"run_url":os.environ.get("RUN_URL"),"assigned_task":source.get("assigned_task",f"تحلیل تخصصی {manager} برای پایلوت چسب پهن تهران و کرج"),"evidence":observed,"verified_evidence":verified,"observed_evidence_count":len(observed),"unverified_evidence_count":len(observed)-len(verified),"findings":outputs,"specialist_analysis":outputs,"analysis_method":"deterministic_domain_review_of_existing_evidence_based_mission_report","analysis_limitations":["این تحلیل فقط گزارش و شواهد موجود را ارزیابی می‌کند؛ منابع بیرونی تازه‌ای استعلام نشده‌اند.","وجود source و verified در ورودی به‌معنی راستی‌آزمایی مستقل مجدد در این اجرا نیست."],"outputs":[],"missing_inputs":missing,"risks":risks,"next_actions":next_actions,"approval_requests":[],"external_actions_performed":False,"kpi_records":extract_manager_kpi_records(manager, source)}

def main():
    parser=argparse.ArgumentParser(); parser.add_argument("--manager",required=True); parser.add_argument("--input",default="input/source-report.json"); parser.add_argument("--output-dir",default="output"); args=parser.parse_args()
    source=json.loads(Path(args.input).read_text(encoding="utf-8")); report=analyze(args.manager,source)
    out=Path(args.output_dir); out.mkdir(parents=True,exist_ok=True)
    (out/"manager-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    lines=[f"# MEVERD specialist analysis — {args.manager}","",f"- Mission: {report['mission_id']}",f"- Status: {report['status']}",f"- Observed evidence references: {len(report['evidence'])}",f"- Independently verified evidence references: {len(report.get('verified_evidence', []))}","","## Findings",json.dumps(report["specialist_analysis"],ensure_ascii=False,indent=2),"","## Missing real inputs",*[f"- {x}" for x in report["missing_inputs"]],"","## Next actions",*[f"- {x}" for x in report["next_actions"]],"","## Risks",*[f"- {x}" for x in report["risks"]],"","No external action, purchase, payment, campaign, or customer/supplier contact was performed."]
    (out/"manager-report.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(json.dumps({"mission_id":report["mission_id"],"manager_id":args.manager,"status":report["status"],"analysis_performed":True,"verified_evidence_count":len(report.get("verified_evidence", [])),"observed_evidence_count":len(report["evidence"])},ensure_ascii=False))
if __name__=="__main__": main()
