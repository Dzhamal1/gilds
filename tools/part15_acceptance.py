"""Воспроизводимый протокол 19 сценариев из раздела 6 локального плана.

Сценарии выполняются на отдельных учебных базах. Браузерные проверки
не подменяются DOM-тестами: если браузер недоступен, статус «не пройдено».
"""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'source'
TESTS = ROOT / 'tests'

# Точное сопоставление проверяемого бизнес-результата с тестами. Полный прогон
# wizard.py --part13 --check-only обязателен в дополнение к этой матрице.
SCENARIOS = {
    1: ('Чистый запуск и индивидуальные назначения', [
        'test_wizard.TestWizard.test_initialization_and_repeat_protection',
        'test_part13_launch.Part13LaunchTests.test_full_part13_http_reference_and_scoped_panels']),
    2: ('Кандидат: дозапрос, проверка, решение и финансовый шлюз', [
        'test_membership7.Membership7Test.test_submit_register_incomplete_return_and_frozen_versions',
        'test_membership7.Membership7Test.test_all_stages_aggregate_finance_and_effective_gate',
        'test_part11_launch.Part11Launch.test_actual_complete_membership_finance_marker_http']),
    3: ('Две области: карточки, файлы, поиск и экспорт', [
        'test_part06_routes.Part06Routes.test_seeded_role_counts_search_files_and_actions',
        'test_organization.Organizations.test_file_visibility_download_and_parent',
        'test_portfolio8.Portfolio8Tests.test_scope_and_confirmed_facts',
        'test_part15_acceptance.Part15Acceptance.test_contract_approval_file_privacy_and_restored_state']),
    4: ('Договор, допсоглашение, повторная закупка и риск', [
        'test_contracts.ContractTests.test_amendment_independent_review_freezes_original',
        'test_portfolio8.Portfolio8Tests.test_repeat_comparison_decimal_cycle_scope_and_stale',
        'test_part8_launch.Part8Launch.test_live_routes_risk_and_import_scope']),
    5: ('Риск, график, проверка, акт и возражение', [
        'test_control9_schedule.ScheduleTests.test_actual_notice_program_checklist_evidence_and_findings',
        'test_control9_acts.ActsTests.test_issued_public_objection_collective_handoff',
        'test_control9_acts.ActsTests.test_foreign_or_tampered_finding_prevents_act_approval',
        'test_part10_12_launch.FullFixtureTests.test_verified_council_record_controls_new_plan']),
    6: ('ДК: решение, обжалование, исполнение', [
        'test_discipline10.DisciplineTests.test_manual_process_and_public_scope',
        'test_discipline10.DisciplineTests.test_appeal_council_record_independent_no_membership_change',
        'test_discipline10.DisciplineTests.test_full_kk_remediation_closes_only_after_external_record']),
    7: ('Частичное устранение, доказательство и запрет преждевременного закрытия', [
        'test_control9_findings.FindingsTests.test_independent_verification_partial_remediation_and_close',
        'test_control9_acts.ActsTests.test_close_only_after_verified_remediation_with_actual_evidence',
        'test_control9_member.MemberRequests.test_deliver_submit_return_and_verify']),
    8: ('Выписка, частичный платёж, повтор и расхождение', [
        'test_finance11_reconcile.ReconcileTests.test_bom_preview_and_repeated_hash_no_events',
        'test_finance11_ledger.LedgerTests.test_transfer_pair_same_fund_atomic_and_cross_fund_blocked',
        'test_finance11_obligations.ObligationsTests.test_partial_excess_and_exact_match',
        'test_finance11_reconcile.ReconcileTests.test_duplicate_and_conflict_quarantine_no_guessing']),
    9: ('КФ: дело, полномочия, выплата и финансовое доказательство', [
        'test_legal10.LegalTests.test_manual_unverified_debt_never_authorizes_recovery',
        'test_legal10.LegalTests.test_cf_payout_requires_recorded_council_protocol_and_separate_confirmation',
        'test_legal10.LegalTests.test_actual_verified_finance_packet_requires_full_month_and_allocated_receipt',
        'test_finance11_loans.LoanTests.test_actual_cross_t3_t4_conservation']),
    10: ('Решение, поручение, отчёт, перенос и закрытие', [
        'test_governance12_execution.ExecutionTests.test_lifecycle_and_president_closure_only',
        'test_tasks6.Tasks6Test.test_transfer_requires_accept_and_preserves_deadline',
        'test_tasks6.Tasks6Test.test_workflow_independence_version_and_open']),
    11: ('Замещение, отзыв и передача ответственности', [
        'test_access.AccessTest.test_substitute_and_revoke_parent',
        'test_access.AccessTest.test_handover_approval_and_acceptance',
        'test_access.AccessTest.test_expiry_session_and_audit',
        'test_risks8.RiskTests.test_three_functions_scope_and_revocation']),
    12: ('Обмен: изменение, конфликт, отказ, повтор', [
        'test_exchange13.Exchange13Tests.test_conflict_stale_and_failure_preserve_snapshot',
        'test_exchange13_bridge.BridgeTests.test_conflict_after_proposal_blocks_final_confirm_and_allows_reject',
        'test_monitor13.MonitorTests.test_error_retry_and_last_success',
        'test_monitor13.MonitorTests.test_seven_days_idempotent_slots_and_monthly']),
    13: ('Документ, согласование, учебная отправка и архив', [
        'test_documents6.Documents6Test.test_review_return_independent_approval_and_member_visibility',
        'test_documents6.Documents6Test.test_local_queue_export_and_member_archive_scope',
        'test_documents6.Documents6Test.test_approved_file_seal_and_archive_open_task']),
    14: ('Публичная витрина (отложена) — проверка отсутствия внешней публикации', [
        'test_bulletin13.BulletinTests.test_scope_lists_and_no_publication_endpoint']),
    15: ('Помощники: источник, проект, отключение, новый расчёт', [
        'test_assistants13.Native.test_real_native_adapters',
        'test_assistants13.Native.test_scope_and_stale_toggle',
        'test_assistants13.Native.test_time_sensitive_draft_needs_new_run']),
    16: ('Копия, повреждение отдельной БД, восстановление файла и прав', [
        'test_wizard.TestWizard.test_backup_restore',
        'test_part15_acceptance.Part15Acceptance.test_contract_approval_file_privacy_and_restored_state']),
    17: ('АХО, агент, комитет и эксперт: назначение и отказ', [
        'test_governance12_services.ServicesTests.test_aho_end_to_end_and_independent_close',
        'test_governance12_services.ServicesTests.test_agents_exact_org_scope_and_expiry',
        'test_governance12_services.ServicesTests.test_committee_recommendation_only_and_no_cross_scope',
        'test_governance12_services.ServicesTests.test_expired_mandate_denies_existing_session']),
    18: ('Доступность: клавиатура, адаптивность, 200% и обратная связь', []),
    19: ('Организация, два договора, общий объект, версии и подтверждение', [
        'test_organization.Organizations.test_version_history_and_protected_request',
        'test_contracts.ContractTests.test_shared_object_isolation',
        'test_contracts.ContractTests.test_version_duplicate_link_and_revoke',
        'test_part03_routes.Part03Routes.test_actual_http_member_draft_review_and_shared_object_projection']),
}

BROWSER_SCRIPTS = tuple(TESTS / 'browser' / f'part{n}_browser_acceptance.py' for n in range(5, 14))


def environment():
    env = {k: v for k, v in os.environ.items() if not k.startswith('GUILD_')}
    env.update(PYTHONPATH=os.pathsep.join((str(ROOT), str(SOURCE))), PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
    return env


def invoke(command, timeout=180, browser_report=False):
    """В протокол не попадают реальные токены, пароли и тела ответов API."""
    try:
        p = subprocess.run(command, cwd=ROOT, env=environment(), capture_output=True,
                           text=True, encoding='utf-8', errors='replace', timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {'exit_code': 1, 'error_type': type(exc).__name__}
    output = p.stdout + '\n' + p.stderr
    matches = re.findall(r'Ran (\d+) tests? in ([\d.]+)s', output)
    skip = re.search(r'OK \(skipped=(\d+)\)', output)
    result = {'exit_code': p.returncode, 'tests': int(matches[-1][0]) if matches else None,
              'seconds': float(matches[-1][1]) if matches else None, 'skipped': int(skip[1]) if skip else 0,
              'failures': re.findall(r'^(?:FAIL|ERROR): ([^\r\n]+)', output, flags=re.MULTILINE)[:20]}
    if browser_report:
        for line in reversed(p.stdout.splitlines()):
            try:
                browser = json.loads(line)
            except (TypeError, ValueError):
                continue
            if isinstance(browser, dict) and 'status' in browser:
                result['reported_status'] = browser['status']
                if 'reason' in browser:
                    result['reason'] = str(browser['reason'])[:300]
                result['checks'] = [{k: v for k, v in check.items() if k in ('check','status','note','mobile_width')}
                                    for check in browser.get('checks', []) if isinstance(check, dict)]
                break
    return result


def run_browser(browser):
    results = {}
    for script in BROWSER_SCRIPTS:
        if not script.is_file():
            results[script.name] = {'status': 'not-tested', 'reason': 'Нет сценария'}
            continue
        cmd = [sys.executable, str(script)] + (['--browser', browser] if browser else [])
        item = invoke(cmd, timeout=180, browser_report=True)
        item['status'] = {0: 'passed', 2: 'not-tested'}.get(item['exit_code'], 'failed')
        results[script.name] = item
        print(f'{script.name}: {item["status"]}', flush=True)
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'pilot-work-part13' / 'acceptance15.json')
    parser.add_argument('--scenario', type=int, choices=SCENARIOS, action='append', help='Повторяемый номер сценария; без параметра выполнить все')
    parser.add_argument('--browser-checks', action='store_true', help='Попытаться выполнить реальные браузерные сценарии без установки браузера')
    parser.add_argument('--browser', help='Путь к установленному Chrome/Edge/Chromium')
    args = parser.parse_args(argv)
    ids = list(dict.fromkeys(args.scenario or SCENARIOS))
    report = {'time_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
              'manifest_sha256': hashlib.sha256((ROOT / 'manifest.json').read_bytes()).hexdigest(),
              'profile': 'local pilot 1–13; part 14 deferred', 'results': {}, 'browser': {}}
    failed = False
    for n in ids:
        title, tests = SCENARIOS[n]
        if not tests:
            item = {'status': 'not-tested', 'reason': 'Требуется реальный браузер и ручная проверка масштаба 200% / доступности'}
        else:
            item = invoke([sys.executable, str(TESTS / 'run.py'), 'cases', *tests])
            ok = item['exit_code'] == 0 and item.get('tests') == len(tests) and not item['skipped']
            item['status'] = 'deferred' if n == 14 and ok else 'passed-tests' if ok else 'failed'
            if n == 14 and ok:
                item['reason'] = 'Проверен запрет публикации; собственно витрина не реализована по решению заказчика'
            failed |= not ok
        report['results'][str(n)] = {'title': title, 'test_ids': tests, **item}
        print(f'{n:02}. {title}: {item["status"]}', flush=True)
    if args.browser_checks or args.browser:
        report['browser'] = run_browser(args.browser)
        failed |= any(item['status'] == 'failed' for item in report['browser'].values())
    # Даже если автоматические browser checks пройдены, native zoom 200% и
    # полноценная проверка ограничений зрения требуют отдельного подтверждения.
    report['limitations'] = ['Тесты охватывают локальные правила и отдельные участки сквозных сценариев; не утверждают фактическую эксплуатацию.',
        'Публичный контур отложен; внешние интеграции и промышленная оценка не проводятся.',
        'Нативный масштаб браузера 200%, ручная доступность и установка на чистом Windows требуют фактической проверки.']
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + '.tmp')
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(args.output)
    print('Протокол:', args.output)
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
