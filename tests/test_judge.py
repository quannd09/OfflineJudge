"""Automated tests for OfflineJudge core grading, Excel I/O, security, GitHub client, and HTTP server."""

from __future__ import annotations

import base64
import io
import json
import tempfile
import threading
import unittest
import urllib.request
import zipfile
from pathlib import Path
from unittest import mock

import openpyxl

from judge.aggregator import aggregate_results
from judge.checker import check_output
from judge.engine import discover_testcase_specs, grade_submission, load_problems
from judge.excel_io import (
    create_submission_template,
    export_summary_excel,
    package_excel_for_upload,
    parse_csv_submissions,
    parse_excel_submissions,
    parse_json_submissions,
)
from judge.github_client import upload_excel_to_github
from judge.models import SubmissionInput
from judge.problems_io import create_or_update_problem, extract_test_pairs_from_zip
from judge.security import safe_resolve_under, sanitize_excel_cell, sanitize_identifier
from judge.server import create_http_server
from judge.storage import collect_inbox_batches, grade_sources

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROBLEMS_DIR = PROJECT_ROOT / "problems"


class TestSecurityAndCheckers(unittest.TestCase):
    def test_sanitize_identifier_valid_and_invalid(self) -> None:
        self.assertEqual(sanitize_identifier("hs_001-A.1"), "hs_001-A.1")
        for bad in ("", "../etc/passwd", "a/b", "a\\b", "-leading", "has space"):
            with self.assertRaises(ValueError):
                sanitize_identifier(bad)

    def test_safe_resolve_under_blocks_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            sub = base / "codes"
            sub.mkdir()
            target = sub / "sol.py"
            target.write_text("print(1)", encoding="utf-8")

            resolved = safe_resolve_under(base, "codes/sol.py")
            self.assertEqual(resolved, target.resolve())

            with self.assertRaises(ValueError):
                safe_resolve_under(base, "../outside.py")
            with self.assertRaises(ValueError):
                safe_resolve_under(base, str(target.resolve()))

    def test_sanitize_excel_cell(self) -> None:
        self.assertEqual(sanitize_excel_cell("=CMD|'/C calc'!A0"), "'=CMD|'/C calc'!A0")
        self.assertEqual(sanitize_excel_cell("+SUM(A1:A2)"), "'+SUM(A1:A2)")
        self.assertEqual(sanitize_excel_cell(-42.5), -42.5)
        self.assertEqual(sanitize_excel_cell(100), 100)
        self.assertEqual(sanitize_excel_cell("Nguyen Van A"), "Nguyen Van A")

    def test_checkers_token_exact_float(self) -> None:
        ok, _ = check_output("10 20\n", "  10   20 \r\n", "token")
        self.assertTrue(ok)

        ok_ex, _ = check_output("a  \nb\n", "a\nb\n\n", "exact")
        self.assertTrue(ok_ex)
        bad_ex, _ = check_output("a b\n", "a  b\n", "exact")
        self.assertFalse(bad_ex)

        ok_fl, _ = check_output("2.333333", "2.33339", "float", epsilon=1e-4)
        self.assertTrue(ok_fl)
        bad_fl, _ = check_output("2.333333", "2.34", "float", epsilon=1e-4)
        self.assertFalse(bad_fl)


class TestGradingEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.problems = load_problems(PROBLEMS_DIR)

    def _sub(self, sub_id: str, lang: str, code: str, problem_id: str = "APLUSB") -> SubmissionInput:
        return SubmissionInput(
            submission_id=sub_id,
            user_id="tester1",
            full_name="Tester One",
            group="T1",
            problem_id=problem_id,
            language=lang,
            source_code=code,
            submitted_at="2026-12-14 09:00:00",
            batch_name="unit.xlsx",
            content_hash="hash1",
        )

    def test_cpp_ac_wa_ce_rte(self) -> None:
        ac_res = grade_submission(
            self._sub(
                "S-CPP-AC",
                "cpp",
                "#include <iostream>\nint main(){long long a,b; std::cin>>a>>b; std::cout<<a+b<<'\\n';}",
            ),
            self.problems,
            PROBLEMS_DIR,
        )
        self.assertEqual(ac_res.verdict, "AC")
        self.assertEqual(ac_res.score, 100.0)
        self.assertEqual(ac_res.passed_tests, 5)

        wa_res = grade_submission(
            self._sub(
                "S-CPP-WA",
                "cpp",
                "#include <iostream>\nint main(){int a,b; std::cin>>a>>b; std::cout<<a+b<<'\\n';}",
            ),
            self.problems,
            PROBLEMS_DIR,
        )
        self.assertEqual(wa_res.verdict, "WA")
        self.assertEqual(wa_res.passed_tests, 3)
        self.assertEqual(wa_res.score, 60.0)

        ce_res = grade_submission(
            self._sub("S-CPP-CE", "cpp", "int main() { unknown_sym; }"),
            self.problems,
            PROBLEMS_DIR,
        )
        self.assertEqual(ce_res.verdict, "CE")
        self.assertEqual(ce_res.score, 0.0)
        self.assertTrue(len(ce_res.compile_output) > 0)

        rte_res = grade_submission(
            self._sub("S-CPP-RTE", "cpp", "int main(){ return 7; }"),
            self.problems,
            PROBLEMS_DIR,
        )
        self.assertEqual(rte_res.verdict, "RTE")
        self.assertEqual(rte_res.score, 0.0)

    def test_python_ac_tle_ce_rte(self) -> None:
        ac_res = grade_submission(
            self._sub("S-PY-AC", "py", "a, b = map(int, input().split())\nprint(a + b)\n"),
            self.problems,
            PROBLEMS_DIR,
        )
        self.assertEqual(ac_res.verdict, "AC")
        self.assertEqual(ac_res.score, 100.0)

        ce_res = grade_submission(
            self._sub("S-PY-CE", "py", "def broken(:\n    pass\n"),
            self.problems,
            PROBLEMS_DIR,
        )
        self.assertEqual(ce_res.verdict, "CE")

        rte_res = grade_submission(
            self._sub("S-PY-RTE", "py", "raise RuntimeError('boom')\n"),
            self.problems,
            PROBLEMS_DIR,
        )
        self.assertEqual(rte_res.verdict, "RTE")

        # Fast TLE check using custom low time limit problem
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp) / "problems"
            prob_dir = pdir / "FAST_TLE"
            (prob_dir / "tests").mkdir(parents=True)
            (prob_dir / "problem.json").write_text(
                json.dumps(
                    {
                        "problem_id": "FAST_TLE",
                        "title": "Fast TLE",
                        "time_limit_ms": 250,
                        "memory_limit_mb": 256,
                        "max_score": 100,
                    }
                ),
                encoding="utf-8",
            )
            (prob_dir / "tests" / "01.in").write_text("1\n", encoding="utf-8")
            (prob_dir / "tests" / "01.out").write_text("1\n", encoding="utf-8")
            custom_probs = load_problems(pdir)
            tle_res = grade_submission(
                self._sub("S-PY-TLE", "py", "while True:\n    pass\n", problem_id="FAST_TLE"),
                custom_probs,
                pdir,
            )
            self.assertEqual(tle_res.verdict, "TLE")
            self.assertEqual(tle_res.score, 0.0)


class TestExcelPackagingAggregationAndServer(unittest.TestCase):
    def test_template_and_end_to_end_grading(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            tpl_path = base / "template.xlsx"
            create_submission_template(tpl_path)
            self.assertTrue(tpl_path.exists())

            results_dir = base / "results"
            docs_data_dir = base / "docs_data"
            summary = grade_sources(
                excel_files=[tpl_path],
                problems_dir=PROBLEMS_DIR,
                results_dir=results_dir,
                docs_data_dir=docs_data_dir,
            )

            self.assertEqual(summary["newly_graded"], 7)
            self.assertEqual(summary["total_submissions"], 7)
            lb = summary["leaderboard"]
            self.assertEqual(lb["overview"]["total_users"], 3)

            users = {u["user_id"]: u for u in lb["users"]}
            self.assertEqual(users["hs001"]["rank"], 1)
            self.assertEqual(users["hs001"]["total_score"], 300.0)
            self.assertEqual(users["hs002"]["rank"], 2)
            self.assertEqual(users["hs002"]["total_score"], 160.0)
            self.assertEqual(users["hs003"]["rank"], 3)
            self.assertEqual(users["hs003"]["total_score"], 100.0)

            # Second run should skip all cached submissions
            summary2 = grade_sources(
                excel_files=[tpl_path],
                problems_dir=PROBLEMS_DIR,
                results_dir=results_dir,
                docs_data_dir=docs_data_dir,
            )
            self.assertEqual(summary2["newly_graded"], 0)
            self.assertEqual(summary2["skipped_cached"], 7)

            # Verify 3-sheet summary Excel and formula neutralization
            summary_xlsx = results_dir / "summary_by_user.xlsx"
            self.assertTrue(summary_xlsx.exists())
            wb = openpyxl.load_workbook(summary_xlsx)
            self.assertEqual(wb.sheetnames, ["Leaderboard", "Submissions", "Problem Stats"])
            wb.close()

    def test_vietnamese_headers_and_package_external_source_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            code_dir = base / "codes"
            code_dir.mkdir()
            (code_dir / "aplusb.py").write_text("a, b = map(int, input().split())\nprint(a + b)\n", encoding="utf-8")

            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Submissions"
            ws.append(["Ma hoc sinh", "Ho ten", "Lop", "Ma bai", "Duong dan", "Ngon ngu"])
            ws.append(["sv01", "Nguyen Van Binh", "12A", "APLUSB", "codes/aplusb.py", ""])
            raw_xlsx = base / "raw.xlsx"
            wb.save(raw_xlsx)

            parsed = parse_excel_submissions(raw_xlsx, code_root=base)
            self.assertEqual(len(parsed), 1)
            self.assertEqual(parsed[0].full_name, "Nguyen Van Binh")
            self.assertEqual(parsed[0].language, "py")
            self.assertIn("print(a + b)", parsed[0].source_code)

            pkg_xlsx = base / "packaged.xlsx"
            _, cnt = package_excel_for_upload(raw_xlsx, pkg_xlsx, code_root=base)
            self.assertEqual(cnt, 1)

            # Packaged workbook should parse without needing code_root
            re_parsed = parse_excel_submissions(pkg_xlsx)
            self.assertEqual(re_parsed[0].source_code, parsed[0].source_code)

            # Verify formula injection neutralized in export_summary_excel
            problems = load_problems(PROBLEMS_DIR)
            res = grade_submission(re_parsed[0], problems, PROBLEMS_DIR).to_dict()
            res["full_name"] = "=EVIL()"
            lb = aggregate_results([res], problems)
            out_xlsx = base / "summary.xlsx"
            export_summary_excel(lb, [res], out_xlsx)
            out_wb = openpyxl.load_workbook(out_xlsx)
            self.assertEqual(out_wb["Leaderboard"]["C2"].value, "'=EVIL()")
            out_wb.close()

    def test_github_client_upload_mocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            xlsx = Path(tmp) / "batch.xlsx"
            create_submission_template(xlsx)

            captured_requests = []

            def fake_urlopen(req, timeout=30):
                captured_requests.append((req.get_method(), req.full_url, req.headers, req.data))
                resp = mock.MagicMock()
                if req.get_method() == "GET":
                    import urllib.error

                    raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b"{}"))
                resp.status = 201
                resp.headers = {"Content-Type": "application/json"}
                resp.read.return_value = json.dumps(
                    {
                        "commit": {"sha": "abc123456789"},
                        "content": {"html_url": "https://github.com/u/r/blob/main/inbox/x.xlsx"},
                    }
                ).encode("utf-8")
                resp.__enter__ = lambda s: s
                resp.__exit__ = lambda s, *a: False
                return resp

            with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                info = upload_excel_to_github(xlsx, repo="owner/repo", token="tok_test", branch="main")

            self.assertEqual(info["commit_sha"], "abc123456789")
            self.assertTrue(info["remote_path"].startswith("inbox/"))
            put_calls = [c for c in captured_requests if c[0] == "PUT"]
            self.assertEqual(len(put_calls), 1)
            payload = json.loads(put_calls[0][3].decode("utf-8"))
            self.assertEqual(base64.b64decode(payload["content"]), xlsx.read_bytes())

    def test_http_server_submit_and_fetch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            inbox_dir = base / "inbox"
            results_dir = base / "results"
            docs_dir = PROJECT_ROOT / "docs"
            tpl = base / "submit.xlsx"
            create_submission_template(tpl)

            # Use a separate docs copy so test doesn't touch repo docs/data
            test_docs = base / "docs"
            test_docs.mkdir()
            (test_docs / "index.html").write_text("<h1>OK</h1>", encoding="utf-8")

            server = create_http_server(
                host="127.0.0.1",
                port=0,
                problems_dir=PROBLEMS_DIR,
                inbox_dir=inbox_dir,
                results_dir=results_dir,
                docs_dir=test_docs,
            )
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=5) as r:
                    health = json.loads(r.read().decode("utf-8"))
                    self.assertEqual(health["status"], "ok")

                body = json.dumps(
                    {
                        "filename": "class_11a1.xlsx",
                        "content_base64": base64.b64encode(tpl.read_bytes()).decode("ascii"),
                    }
                ).encode("utf-8")
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/submit-excel",
                    data=body,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=30) as r:
                    submit_resp = json.loads(r.read().decode("utf-8"))
                    self.assertEqual(submit_resp["status"], "ok")
                    self.assertEqual(submit_resp["newly_graded"], 7)

                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/leaderboard", timeout=5) as r:
                    lb = json.loads(r.read().decode("utf-8"))
                    self.assertEqual(lb["overview"]["total_users"], 3)

                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/download/summary.xlsx", timeout=5) as r:
                    xlsx_bytes = r.read()
                    self.assertTrue(xlsx_bytes.startswith(b"PK\x03\x04"))
            finally:
                server.shutdown()
                server.server_close()

    def test_json_and_csv_batch_and_google_form_headers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            inbox = base / "inbox"
            inbox.mkdir()

            # 1. Google Apps Script JSON payload
            json_path = inbox / "gsheet_01.json"
            json_path.write_text(
                json.dumps(
                    {
                        "batch_name": "gsheet_01.json",
                        "submissions": [
                            {
                                "submission_id": "GS-2-AABBCCDD",
                                "user_id": "hs101",
                                "full_name": "Tran An",
                                "group": "10A",
                                "problem_id": "APLUSB",
                                "language": "py",
                                "source_code": "a,b=map(int,input().split())\nprint(a+b)\n",
                                "submitted_at": "2026-12-14 20:00:00",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            # 2. Google Sheets CSV export with Google Form Vietnamese headers
            csv_path = inbox / "form_export.csv"
            csv_path.write_text(
                "\ufeff"
                "Dấu thời gian,Mã học sinh (user_id),Họ và tên (full_name),Lớp / Nhóm (group),Mã bài tập (problem_id),Ngôn ngữ (language),Mã nguồn (source_code)\n"
                '2026-12-14 20:05:00,hs102,"Le Binh",10B,ARRAY_SUM,py,"import sys\nd=list(map(int,sys.stdin.read().split()))\na=d[1:1+d[0]]\nprint(sum(a),max(a))"\n',
                encoding="utf-8",
            )

            # 3. Excel exported from Google Sheets with Form headers
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.append(
                [
                    "Dấu thời gian",
                    "Mã học sinh (user_id)",
                    "Họ và tên (full_name)",
                    "Lớp / Nhóm (group)",
                    "Mã bài tập (problem_id)",
                    "Ngôn ngữ (language)",
                    "Mã nguồn (source_code)",
                ]
            )
            ws.append(
                [
                    "2026-12-14 20:06:00",
                    "hs103",
                    "Pham Chi",
                    "10C",
                    "FLOAT_AVG",
                    "py",
                    "import sys\nd=list(map(float,sys.stdin.read().split()))\nn=int(d[0])\nprint(sum(d[1:1+n])/n)\n",
                ]
            )
            xlsx_path = inbox / "form_export.xlsx"
            wb.save(xlsx_path)

            parsed_json = parse_json_submissions(json_path)
            self.assertEqual(len(parsed_json), 1)
            self.assertEqual(parsed_json[0].submission_id, "GS-2-AABBCCDD")

            parsed_csv = parse_csv_submissions(csv_path)
            self.assertEqual(len(parsed_csv), 1)
            self.assertEqual(parsed_csv[0].user_id, "hs102")
            self.assertEqual(parsed_csv[0].problem_id, "ARRAY_SUM")

            batches = collect_inbox_batches(inbox)
            self.assertEqual(len(batches), 3)

            results_dir = base / "results"
            summary = grade_sources(
                excel_files=batches,
                problems_dir=PROBLEMS_DIR,
                results_dir=results_dir,
            )
            self.assertEqual(summary["newly_graded"], 3)
            self.assertEqual(summary["leaderboard"]["overview"]["total_users"], 3)
            for u in summary["leaderboard"]["users"]:
                self.assertEqual(u["total_score"], 100.0)

    def test_problem_creation_zip_themis_and_http_api(self) -> None:
        # Build a Themis-style zip with Test2 before Test10 natural order
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("Test10/BAI.INP", "10 20\n")
            zf.writestr("Test10/BAI.OUT", "30\n")
            zf.writestr("Test2/BAI.INP", "2 3\n")
            zf.writestr("Test2/BAI.OUT", "5\n")
        pairs = extract_test_pairs_from_zip(buf.getvalue())
        self.assertEqual(len(pairs), 2)
        self.assertEqual(pairs[0][0], "01")
        self.assertEqual(pairs[0][1], b"2 3\n")
        self.assertEqual(pairs[1][0], "02")
        self.assertEqual(pairs[1][1], b"10 20\n")

        # Reject zip traversal
        bad_buf = io.BytesIO()
        with zipfile.ZipFile(bad_buf, "w") as zf:
            zf.writestr("../evil.in", "1")
            zf.writestr("../evil.out", "1")
        with self.assertRaises(ValueError):
            extract_test_pairs_from_zip(bad_buf.getvalue())

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            pdir = base / "problems"
            inbox_dir = base / "inbox"
            results_dir = base / "results"
            docs_dir = base / "docs"
            docs_dir.mkdir()
            (docs_dir / "index.html").write_text("<h1>OK</h1>", encoding="utf-8")

            info = create_or_update_problem(
                problems_dir=pdir,
                problem_id="TWO_MUL",
                title="Tích hai số",
                zip_bytes=buf.getvalue(),
            )
            self.assertEqual(info["test_count"], 2)

            probs = load_problems(pdir)
            res = grade_submission(
                SubmissionInput(
                    submission_id="S-MUL",
                    user_id="hs99",
                    full_name="HS 99",
                    group="12A",
                    problem_id="TWO_MUL",
                    language="py",
                    source_code="a,b=map(int,input().split())\nprint(a+b)\n",
                ),
                probs,
                pdir,
            )
            self.assertEqual(res.verdict, "AC")

            server = create_http_server("127.0.0.1", 0, pdir, inbox_dir, results_dir, docs_dir)
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                post_body = json.dumps(
                    {
                        "problem_id": "INLINE_SUB",
                        "title": "Hiệu hai số",
                        "time_limit_ms": 1000,
                        "memory_limit_mb": 256,
                        "max_score": 100,
                        "scoring_mode": "ioi",
                        "checker": "token",
                        "inline_tests": [
                            {"input": "10 3\n", "output": "7\n"},
                            {"input": "5 8\n", "output": "-3\n"},
                        ],
                    }
                ).encode("utf-8")
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/problems",
                    data=post_body,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=10) as r:
                    resp = json.loads(r.read().decode("utf-8"))
                    self.assertEqual(resp["status"], "ok")
                    self.assertEqual(resp["problem"]["test_count"], 2)

                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/problems", timeout=10) as r:
                    cat = json.loads(r.read().decode("utf-8"))
                    ids = [p["problem_id"] for p in cat]
                    self.assertIn("TWO_MUL", ids)
                    self.assertIn("INLINE_SUB", ids)
            finally:
                server.shutdown()
                server.server_close()

    def test_usaco_tests_zip_discovery_and_cpp_grade(self) -> None:
        probs = load_problems(PROBLEMS_DIR)
        self.assertEqual(len(discover_testcase_specs(PROBLEMS_DIR / "USACO23JAN_G1")), 15)
        self.assertEqual(len(discover_testcase_specs(PROBLEMS_DIR / "USACO23JAN_G2")), 20)
        self.assertEqual(len(discover_testcase_specs(PROBLEMS_DIR / "USACO23JAN_G3")), 21)

        moo_route_cpp = r"""
#include <iostream>
#include <vector>
using namespace std;
static const long long MOD = 1000000007LL;
long long modpow(long long a, long long e) {
    long long r = 1;
    while (e > 0) {
        if (e & 1) r = (r * a) % MOD;
        a = (a * a) % MOD;
        e >>= 1;
    }
    return r;
}
int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int n;
    if (!(cin >> n)) return 0;
    vector<int> b(n);
    int maxv = 1;
    for (int i = 0; i < n; ++i) {
        int a; cin >> a;
        b[i] = a / 2;
        if (b[i] > maxv) maxv = b[i];
    }
    vector<long long> fact(maxv + 1, 1), invf(maxv + 1, 1);
    for (int i = 1; i <= maxv; ++i) fact[i] = (fact[i - 1] * i) % MOD;
    invf[maxv] = modpow(fact[maxv], MOD - 2);
    for (int i = maxv; i >= 1; --i) invf[i - 1] = (invf[i] * i) % MOD;
    auto comb = [&](int nn, int kk) -> long long {
        if (kk < 0 || kk > nn) return 0;
        return fact[nn] * invf[kk] % MOD * invf[nn - kk] % MOD;
    };
    long long ans = 1;
    for (int i = 0; i + 1 < n; ++i) {
        if (b[i] <= b[i + 1]) {
            ans = (ans * comb(b[i + 1] - 1, b[i] - 1)) % MOD;
        } else {
            ans = (ans * comb(b[i], b[i + 1])) % MOD;
        }
    }
    cout << ans << '\n';
    return 0;
}
"""
        res = grade_submission(
            SubmissionInput(
                submission_id="S-USACO-G3",
                user_id="verifier",
                full_name="Verifier",
                group="VOI",
                problem_id="USACO23JAN_G3",
                language="cpp",
                source_code=moo_route_cpp,
            ),
            probs,
            PROBLEMS_DIR,
        )
        self.assertEqual(res.verdict, "AC")
        self.assertEqual(res.passed_tests, 21)
        self.assertEqual(res.score, 1000.0)


if __name__ == "__main__":
    unittest.main()
