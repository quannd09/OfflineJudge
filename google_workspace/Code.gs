/**
 * OfflineJudge - Tích hợp Google Form + Google Sheets -> GitHub Actions
 *
 * Cách dùng nhanh (cài đặt 1 lần):
 * 1. Tạo một Google Sheet mới trên Google Drive.
 * 2. Vào Tiện ích mở rộng -> Apps Script, dán toàn bộ file này vào Code.gs và bấm Lưu.
 * 3. Chọn hàm createSubmissionFormAndSheet -> bấm Chạy -> cấp quyền.
 * 4. Quay lại Google Sheet (bấm F5 nếu cần), chọn menu OfflineJudge -> Cài đặt GitHub Token.
 */

var DEFAULT_REPO = "quannd09/OfflineJudge";
var DEFAULT_BRANCH = "main";
var DEFAULT_PROBLEMS = ["USACO23JAN_G1", "USACO23JAN_G2", "USACO23JAN_G3", "APLUSB", "ARRAY_SUM", "FLOAT_AVG"];
var DEFAULT_LANGUAGES = ["cpp", "c", "py"];

function onOpen() {
  try {
    SpreadsheetApp.getUi()
      .createMenu("OfflineJudge")
      .addItem("Tạo Google Form nộp bài (lần đầu)", "createSubmissionFormAndSheet")
      .addItem("Cập nhật tiếng Việt có dấu cho Form cũ", "updateExistingFormToVietnamese")
      .addItem("Đồng bộ danh sách bài tập vào Form", "syncProblemsFromGitHub")
      .addSeparator()
      .addItem("Cài đặt GitHub Token", "configureGitHubToken")
      .addItem("Kiểm tra kết nối GitHub", "checkGitHubConnection")
      .addItem("Đổi GitHub Repo / Nhánh", "configureGitHubRepo")
      .addSeparator()
      .addItem("Đẩy bài mới lên GitHub chấm ngay", "pushNewSubmissionsToGitHub")
      .addItem("Cập nhật bảng điểm từ GitHub", "pullLeaderboardToSheet")
      .addSeparator()
      .addItem("Bật tự động chấm mỗi 5 phút", "installAutoSyncTrigger")
      .addItem("Tắt tự động chấm", "removeAutoSyncTrigger")
      .addToUi();
  } catch (err) {
    Logger.log("onOpen skipped (non-UI context): " + err);
  }
}

function createSubmissionFormAndSheet() {
  var props = PropertiesService.getScriptProperties();
  var ss = null;
  try {
    ss = SpreadsheetApp.getActiveSpreadsheet();
  } catch (e) {
    ss = null;
  }
  if (!ss) {
    ss = SpreadsheetApp.create("OfflineJudge - Danh sách bài nộp");
  }

  var form = FormApp.create("Nộp bài lập trình - OfflineJudge");
  form.setDescription(
    "Điền đầy đủ thông tin và dán mã nguồn bài làm. Hệ thống sẽ tự động chuyển về Google Sheet và chấm trên GitHub."
  );
  form.setCollectEmail(false);

  form.addTextItem()
    .setTitle("Mã học sinh (user_id)")
    .setHelpText("Chỉ dùng chữ cái, số, dấu gạch dưới (_) hoặc gạch ngang (-). Ví dụ: hs001")
    .setRequired(true);

  form.addTextItem()
    .setTitle("Họ và tên (full_name)")
    .setHelpText("Ví dụ: Nguyễn Minh Anh")
    .setRequired(true);

  form.addTextItem()
    .setTitle("Lớp / Nhóm (group)")
    .setHelpText("Ví dụ: 11A1")
    .setRequired(false);

  var probItem = form.addListItem();
  probItem.setTitle("Mã bài tập (problem_id)").setRequired(true);
  probItem.setChoiceValues(DEFAULT_PROBLEMS);

  var langItem = form.addListItem();
  langItem.setTitle("Ngôn ngữ (language)").setRequired(true);
  langItem.setChoiceValues(DEFAULT_LANGUAGES);

  form.addParagraphTextItem()
    .setTitle("Mã nguồn (source_code)")
    .setHelpText("Dán toàn bộ code C++, C hoặc Python vào đây.")
    .setRequired(true);

  form.setDestination(FormApp.DestinationType.SPREADSHEET, ss.getId());
  SpreadsheetApp.flush();

  var formUrl = form.getPublishedUrl();
  var editUrl = form.getEditUrl();
  var sheetUrl = ss.getUrl();

  props.setProperty("FORM_URL", formUrl);
  props.setProperty("FORM_EDIT_URL", editUrl);
  props.setProperty("SHEET_ID", ss.getId());
  var activeRepo = getValidRepo_(props);
  if (!props.getProperty("GITHUB_BRANCH")) {
    props.setProperty("GITHUB_BRANCH", DEFAULT_BRANCH);
  }

  ensureTab_(ss, "Bảng điểm");
  writeGuideTab_(ss, formUrl, editUrl, sheetUrl, activeRepo);

  Logger.log("Link Google Form (gửi cho thí sinh): " + formUrl);
  Logger.log("Link Google Sheet: " + sheetUrl);

  notify_(
    "Đã tạo Google Form và liên kết Sheet thành công!\n\n" +
    "Link gửi cho thí sinh:\n" + formUrl + "\n\n" +
    "Link này cũng đã được lưu trong tab Hướng dẫn."
  );
  return formUrl;
}

function updateExistingFormToVietnamese() {
  var props = PropertiesService.getScriptProperties();
  var editUrl = props.getProperty("FORM_EDIT_URL") || "";
  var ss = getTargetSpreadsheet_(props);
  var form = null;

  if (editUrl) {
    form = FormApp.openByUrl(editUrl);
  } else {
    var linkedUrl = ss.getFormUrl();
    if (linkedUrl) {
      form = FormApp.openByUrl(linkedUrl);
    }
  }

  if (!form) {
    notify_("Không tìm thấy Google Form đã liên kết để cập nhật. Hãy chạy tạo Form lần đầu nếu chưa có.");
    return;
  }

  form.setTitle("Nộp bài lập trình - OfflineJudge");
  form.setDescription(
    "Điền đầy đủ thông tin và dán mã nguồn bài làm. Hệ thống sẽ tự động chuyển về Google Sheet và chấm trên GitHub."
  );

  var items = form.getItems();
  for (var i = 0; i < items.length; i++) {
    var item = items[i];
    var title = (item.getTitle() || "").toLowerCase();
    if (title.indexOf("user_id") >= 0 || title.indexOf("hoc sinh") >= 0 || title.indexOf("học sinh") >= 0) {
      item.setTitle("Mã học sinh (user_id)");
      item.setHelpText("Chỉ dùng chữ cái, số, dấu gạch dưới (_) hoặc gạch ngang (-). Ví dụ: hs001");
    } else if (title.indexOf("full_name") >= 0 || title.indexOf("ho va ten") >= 0 || title.indexOf("họ và tên") >= 0) {
      item.setTitle("Họ và tên (full_name)");
      item.setHelpText("Ví dụ: Nguyễn Minh Anh");
    } else if (title.indexOf("group") >= 0 || title.indexOf("lop") >= 0 || title.indexOf("lớp") >= 0) {
      item.setTitle("Lớp / Nhóm (group)");
      item.setHelpText("Ví dụ: 11A1");
    } else if (title.indexOf("problem_id") >= 0 || title.indexOf("bai tap") >= 0 || title.indexOf("bài tập") >= 0) {
      item.setTitle("Mã bài tập (problem_id)");
    } else if (title.indexOf("language") >= 0 || title.indexOf("ngon ngu") >= 0 || title.indexOf("ngôn ngữ") >= 0) {
      item.setTitle("Ngôn ngữ (language)");
    } else if (title.indexOf("source_code") >= 0 || title.indexOf("ma nguon") >= 0 || title.indexOf("mã nguồn") >= 0) {
      item.setTitle("Mã nguồn (source_code)");
      item.setHelpText("Dán toàn bộ code C++, C hoặc Python vào đây.");
    }
  }

  var formUrl = form.getPublishedUrl();
  var currentEditUrl = form.getEditUrl();
  props.setProperty("FORM_URL", formUrl);
  props.setProperty("FORM_EDIT_URL", currentEditUrl);
  writeGuideTab_(ss, formUrl, currentEditUrl, ss.getUrl(), getValidRepo_(props));

  notify_(
    "Đã cập nhật toàn bộ tiêu đề và hướng dẫn trên Google Form cũ sang tiếng Việt có dấu!\n\n" +
    "Link Form giữ nguyên:\n" + formUrl
  );
}

function syncProblemsFromGitHub() {
  var props = PropertiesService.getScriptProperties();
  var repo = getValidRepo_(props);
  var branch = props.getProperty("GITHUB_BRANCH") || DEFAULT_BRANCH;
  var token = getGitHubToken_(props);

  var headers = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "OfflineJudge-AppsScript/1.0"
  };
  if (token) {
    headers["Authorization"] = "Bearer " + token;
  }

  var apiUrl = "https://api.github.com/repos/" + repo + "/contents/problems?ref=" + encodeURIComponent(branch);
  var resp = UrlFetchApp.fetch(apiUrl, {
    method: "get",
    headers: headers,
    muteHttpExceptions: true
  });
  var code = resp.getResponseCode();
  if (code !== 200) {
    notify_("Không lấy được danh sách thư mục problems/ từ GitHub (" + code + "): " + resp.getContentText());
    return;
  }

  var entries = JSON.parse(resp.getContentText());
  var problemIds = [];
  for (var i = 0; i < entries.length; i++) {
    if (entries[i] && entries[i].type === "dir" && entries[i].name) {
      problemIds.push(entries[i].name);
    }
  }
  problemIds.sort();
  if (problemIds.length === 0) {
    notify_("Thư mục problems/ trên GitHub hiện chưa có bài tập nào.");
    return;
  }

  var ss = getTargetSpreadsheet_(props);
  var editUrl = props.getProperty("FORM_EDIT_URL") || "";
  var form = null;
  if (editUrl) {
    form = FormApp.openByUrl(editUrl);
  } else {
    var linkedUrl = ss.getFormUrl();
    if (linkedUrl) {
      form = FormApp.openByUrl(linkedUrl);
    }
  }
  if (!form) {
    notify_("Không tìm thấy Google Form đã liên kết để cập nhật danh sách bài tập.");
    return;
  }

  var updated = false;
  var items = form.getItems();
  for (var j = 0; j < items.length; j++) {
    var item = items[j];
    var title = (item.getTitle() || "").toLowerCase();
    if (title.indexOf("problem_id") >= 0 || title.indexOf("mã bài") >= 0 || title.indexOf("ma bai") >= 0) {
      if (item.getType() === FormApp.ItemType.LIST) {
        item.asListItem().setChoiceValues(problemIds);
        updated = true;
        break;
      }
      if (item.getType() === FormApp.ItemType.MULTIPLE_CHOICE) {
        item.asMultipleChoiceItem().setChoiceValues(problemIds);
        updated = true;
        break;
      }
    }
  }

  if (!updated) {
    notify_("Không tìm thấy câu hỏi danh sách Mã bài tập (problem_id) trong Form.");
    return;
  }

  notify_("Đã đồng bộ " + problemIds.length + " bài tập từ GitHub vào Google Form:\n" + problemIds.join(", "));
}

function configureGitHubToken() {
  var ui = SpreadsheetApp.getUi();
  var props = PropertiesService.getScriptProperties();
  var repo = getValidRepo_(props);
  var branch = props.getProperty("GITHUB_BRANCH") || DEFAULT_BRANCH;

  var tokenResp = ui.prompt(
    "Cài đặt GitHub Token",
    "Dán Fine-grained PAT (quyền Contents: Read and write cho repo " + repo + "):",
    ui.ButtonSet.OK_CANCEL
  );
  if (tokenResp.getSelectedButton() !== ui.Button.OK) return;

  var token = tokenResp.getResponseText().trim();
  if (!token) {
    ui.alert("Bạn chưa dán Token vào ô nhập. Hãy copy token từ GitHub (bắt đầu bằng github_pat_ hoặc ghp_) và thử lại.");
    return;
  }

  var verify = verifyGitHubRepoAccess_(repo, token);
  if (!verify.ok) {
    ui.alert("Token chưa hợp lệ hoặc chưa truy cập được repo " + repo + ":\n" + verify.message);
    return;
  }

  props.setProperty("GITHUB_REPO", repo);
  props.setProperty("GITHUB_BRANCH", branch);
  props.setProperty("GITHUB_TOKEN", token);

  var permText = verify.canPush
    ? "Có quyền ghi (Push OK)."
    : "Cảnh báo: Token chỉ đọc, chưa có quyền Contents: Read and write!";
  ui.alert(
    "Đã lưu GitHub Token (" + maskToken_(token) + ") cho " + repo + " (" + branch + ").\n" + permText
  );
}

function configureGitHubSettings() {
  configureGitHubToken();
}

function configureGitHubRepo() {
  var ui = SpreadsheetApp.getUi();
  var props = PropertiesService.getScriptProperties();
  var currentRepo = getValidRepo_(props);

  var repoResp = ui.prompt(
    "Cấu hình GitHub Repo",
    "Nhập đúng dạng owner/repo (mặc định: " + currentRepo + "):",
    ui.ButtonSet.OK_CANCEL
  );
  if (repoResp.getSelectedButton() !== ui.Button.OK) return;
  var repo = (repoResp.getResponseText() || currentRepo).trim();
  if (!isValidRepoSlug_(repo)) {
    ui.alert("Tên repo không hợp lệ (" + repo + "). Phải có dạng owner/repo, ví dụ: " + DEFAULT_REPO);
    return;
  }

  var branchResp = ui.prompt(
    "Cấu hình Nhánh Git",
    "Nhập tên nhánh (mặc định: " + (props.getProperty("GITHUB_BRANCH") || DEFAULT_BRANCH) + "):",
    ui.ButtonSet.OK_CANCEL
  );
  if (branchResp.getSelectedButton() !== ui.Button.OK) return;
  var branch = (branchResp.getResponseText() || props.getProperty("GITHUB_BRANCH") || DEFAULT_BRANCH).trim();

  props.setProperty("GITHUB_REPO", repo);
  props.setProperty("GITHUB_BRANCH", branch);
  ui.alert("Đã lưu cấu hình repo: " + repo + " (" + branch + ").");
}

function checkGitHubConnection() {
  var props = PropertiesService.getScriptProperties();
  var repo = getValidRepo_(props);
  var branch = props.getProperty("GITHUB_BRANCH") || DEFAULT_BRANCH;
  var token = getGitHubToken_(props);

  if (!token) {
    notify_(
      "Trạng thái kết nối GitHub:\n" +
      "- Repo: " + repo + " (" + branch + ")\n" +
      "- Token trong Google Sheet: CHƯA CÓ.\n\n" +
      "Lưu ý: Nếu bạn đã thêm Token vào GitHub Secrets thì Google Sheet không đọc được từ đó. " +
      "Hãy vào menu OfflineJudge -> Cài đặt GitHub Token để dán trực tiếp vào Google Sheet."
    );
    return;
  }

  var verify = verifyGitHubRepoAccess_(repo, token);
  if (!verify.ok) {
    notify_(
      "Token trong Sheet (" + maskToken_(token) + ") kết nối thất bại tới " + repo + ":\n" + verify.message
    );
    return;
  }

  notify_(
    "Kết nối GitHub OK!\n" +
    "- Repo: " + repo + " (" + branch + ")\n" +
    "- Token: " + maskToken_(token) + "\n" +
    "- Quyền ghi (Contents Write): " + (verify.canPush ? "Đạt" : "THIẾU quyền ghi")
  );
}

function pushNewSubmissionsToGitHub() {
  var props = PropertiesService.getScriptProperties();
  var repo = getValidRepo_(props);
  var branch = props.getProperty("GITHUB_BRANCH") || DEFAULT_BRANCH;
  var token = getGitHubToken_(props);

  if (!token) {
    notify_(
      "Chưa có GITHUB_TOKEN trong Google Sheet.\n" +
      "Hãy vào menu OfflineJudge -> Cài đặt GitHub Token để dán Token trực tiếp vào Sheet."
    );
    return;
  }

  var ss = getTargetSpreadsheet_(props);
  var sheet = findSubmissionSheet_(ss);
  if (!sheet) {
    notify_("Chưa tìm thấy sheet chứa câu trả lời Form (có cột user_id / Mã học sinh).");
    return;
  }

  var lastRow = sheet.getLastRow();
  var lastSynced = parseInt(props.getProperty("LAST_SYNCED_ROW") || "1", 10);
  if (lastRow <= lastSynced) {
    notify_("Không có bài nộp mới nào kể từ lần đẩy trước (dòng " + lastSynced + ").");
    return;
  }

  var lastCol = sheet.getLastColumn();
  var headers = sheet.getRange(1, 1, 1, lastCol).getValues()[0];
  var colIdx = mapSheetHeaders_(headers);
  if (colIdx.user_id < 0 || colIdx.problem_id < 0 || colIdx.source_code < 0) {
    notify_("Sheet thiếu cột bắt buộc (user_id, problem_id, source_code).");
    return;
  }

  var numRows = lastRow - lastSynced;
  var values = sheet.getRange(lastSynced + 1, 1, numRows, lastCol).getValues();
  var submissions = [];

  for (var i = 0; i < values.length; i++) {
    var rowNum = lastSynced + 1 + i;
    var row = values[i];
    var userId = String(row[colIdx.user_id] || "").trim();
    var problemId = String(row[colIdx.problem_id] || "").trim();
    var sourceCode = String(row[colIdx.source_code] || "");
    if (!userId || !problemId || !sourceCode.trim()) {
      continue;
    }

    var fullName = colIdx.full_name >= 0 ? String(row[colIdx.full_name] || "").trim() : userId;
    var group = colIdx.group >= 0 ? String(row[colIdx.group] || "").trim() : "";
    var language = colIdx.language >= 0 ? String(row[colIdx.language] || "").trim() : "cpp";
    var submittedAt = "";
    if (colIdx.submitted_at >= 0 && row[colIdx.submitted_at]) {
      var rawTs = row[colIdx.submitted_at];
      submittedAt = rawTs instanceof Date
        ? Utilities.formatDate(rawTs, "UTC", "yyyy-MM-dd HH:mm:ss")
        : String(rawTs).trim();
    } else {
      submittedAt = Utilities.formatDate(new Date(), "UTC", "yyyy-MM-dd HH:mm:ss");
    }

    var digestBytes = Utilities.computeDigest(
      Utilities.DigestAlgorithm.SHA_256,
      userId + "|" + problemId + "|" + language + "|" + sourceCode
    );
    var hex = bytesToHex_(digestBytes).slice(0, 8).toUpperCase();

    submissions.push({
      submission_id: "GS-" + rowNum + "-" + hex,
      user_id: userId,
      full_name: fullName || userId,
      group: group,
      problem_id: problemId,
      language: language,
      source_code: sourceCode,
      submitted_at: submittedAt
    });
  }

  if (submissions.length === 0) {
    props.setProperty("LAST_SYNCED_ROW", String(lastRow));
    notify_("Các dòng mới đều trống, không có bài nộp hợp lệ để đẩy.");
    return;
  }

  var tsSlug = Utilities.formatDate(new Date(), "UTC", "yyyyMMdd_HHmmss");
  var batchName = "gsheet_" + tsSlug + ".json";
  var remotePath = "inbox/" + batchName;
  var payloadObj = {
    batch_name: batchName,
    source: "google_sheets",
    submissions: submissions
  };
  var jsonStr = JSON.stringify(payloadObj, null, 2);
  var contentB64 = Utilities.base64Encode(
    Utilities.newBlob(jsonStr, "application/json", batchName).getBytes()
  );

  var apiUrl = "https://api.github.com/repos/" + repo + "/contents/" + remotePath;
  var body = {
    message: "chore(inbox): submit " + submissions.length + " submission(s) from Google Sheet",
    content: contentB64,
    branch: branch
  };

  var resp = UrlFetchApp.fetch(apiUrl, {
    method: "put",
    contentType: "application/json",
    headers: {
      "Authorization": "Bearer " + token,
      "Accept": "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "OfflineJudge-AppsScript/1.0"
    },
    payload: JSON.stringify(body),
    muteHttpExceptions: true
  });

  var code = resp.getResponseCode();
  if (code !== 200 && code !== 201) {
    throw new Error("GitHub API lỗi (" + code + "): " + resp.getContentText());
  }

  props.setProperty("LAST_SYNCED_ROW", String(lastRow));
  notify_(
    "Đã đẩy " + submissions.length + " bài nộp mới lên " + repo + " (" + remotePath + ").\n" +
    "GitHub Actions sẽ chấm xong sau khoảng 20-40 giây."
  );
}

function pullLeaderboardToSheet() {
  var props = PropertiesService.getScriptProperties();
  var repo = getValidRepo_(props);
  var branch = props.getProperty("GITHUB_BRANCH") || DEFAULT_BRANCH;
  var token = getGitHubToken_(props);

  var lb = null;
  if (token) {
    var apiUrl = "https://api.github.com/repos/" + repo + "/contents/results/leaderboard.json?ref=" + encodeURIComponent(branch);
    var resp = UrlFetchApp.fetch(apiUrl, {
      method: "get",
      headers: {
        "Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "OfflineJudge-AppsScript/1.0"
      },
      muteHttpExceptions: true
    });
    if (resp.getResponseCode() !== 200) {
      throw new Error("Không đọc được leaderboard.json (" + resp.getResponseCode() + "): " + resp.getContentText());
    }
    var meta = JSON.parse(resp.getContentText());
    var decodedBytes = Utilities.base64Decode(meta.content.replace(/\s/g, ""));
    lb = JSON.parse(Utilities.newBlob(decodedBytes).getDataAsString("UTF-8"));
  } else {
    var rawUrl = "https://raw.githubusercontent.com/" + repo + "/" + encodeURIComponent(branch) + "/results/leaderboard.json";
    var rawResp = UrlFetchApp.fetch(rawUrl, { muteHttpExceptions: true });
    if (rawResp.getResponseCode() !== 200) {
      throw new Error("Không đọc được leaderboard.json (" + rawResp.getResponseCode() + "). Hãy cài đặt GITHUB_TOKEN nếu là repo private.");
    }
    lb = JSON.parse(rawResp.getContentText());
  }

  var ss = getTargetSpreadsheet_(props);
  var sheet = ensureTab_(ss, "Bảng điểm");
  sheet.clearContents();

  var problems = lb.problems || [];
  var headers = ["Hạng", "Mã thí sinh", "Họ và tên", "Lớp / Nhóm", "Tổng điểm", "Bài AC", "Số lần nộp", "Tỉ lệ AC (%)", "Thời gian (ms)"];
  for (var p = 0; p < problems.length; p++) {
    headers.push(problems[p].problem_id);
  }

  var rows = [headers];
  var users = lb.users || [];
  for (var u = 0; u < users.length; u++) {
    var user = users[u];
    var row = [
      user.rank,
      user.user_id,
      user.full_name,
      user.group || "",
      user.total_score,
      user.solved_count,
      user.total_submissions,
      user.ac_rate,
      user.total_best_time_ms
    ];
    for (var k = 0; k < problems.length; k++) {
      var pid = problems[k].problem_id;
      var pinfo = (user.problems || {})[pid];
      row.push(pinfo ? pinfo.best_score : "-");
    }
    rows.push(row);
  }

  sheet.getRange(1, 1, rows.length, headers.length).setValues(rows);
  sheet.getRange(1, 1, 1, headers.length).setFontWeight("bold").setBackground("#047857").setFontColor("#ffffff");
  sheet.setFrozenRows(1);
  sheet.autoResizeColumns(1, headers.length);

  notify_("Đã cập nhật bảng điểm (" + users.length + " thí sinh) vào tab Bảng điểm.");
}

function installAutoSyncTrigger() {
  removeAutoSyncTrigger_(true);
  ScriptApp.newTrigger("pushNewSubmissionsToGitHub")
    .timeBased()
    .everyMinutes(5)
    .create();
  notify_("Đã bật tự động đẩy bài nộp mới lên GitHub mỗi 5 phút.");
}

function removeAutoSyncTrigger() {
  removeAutoSyncTrigger_(false);
}

function removeAutoSyncTrigger_(silent) {
  var triggers = ScriptApp.getProjectTriggers();
  for (var i = 0; i < triggers.length; i++) {
    if (triggers[i].getHandlerFunction() === "pushNewSubmissionsToGitHub") {
      ScriptApp.deleteTrigger(triggers[i]);
    }
  }
  if (!silent) {
    notify_("Đã tắt tự động đồng bộ.");
  }
}

function isValidRepoSlug_(repo) {
  if (!repo) return false;
  var s = String(repo).trim();
  if (s.indexOf("github_pat_") === 0 || s.indexOf("ghp_") === 0) return false;
  return /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(s);
}

function getValidRepo_(props) {
  var raw = (props.getProperty("GITHUB_REPO") || "").trim();
  if (isValidRepoSlug_(raw)) {
    return raw;
  }
  props.setProperty("GITHUB_REPO", DEFAULT_REPO);
  return DEFAULT_REPO;
}

function getGitHubToken_(props) {
  var all = props.getProperties();
  var candidates = ["GITHUB_TOKEN", "github_token", "GH_TOKEN", "gh_token", "TOKEN", "token"];
  for (var i = 0; i < candidates.length; i++) {
    var val = all[candidates[i]];
    if (val && String(val).trim()) {
      return String(val).trim();
    }
  }
  for (var k in all) {
    if (Object.prototype.hasOwnProperty.call(all, k)) {
      if (k.toUpperCase() === "GITHUB_TOKEN" && all[k] && String(all[k]).trim()) {
        return String(all[k]).trim();
      }
    }
  }
  return "";
}

function maskToken_(token) {
  if (!token) return "";
  if (token.length <= 8) return "****";
  return token.slice(0, 4) + "..." + token.slice(-4);
}

function verifyGitHubRepoAccess_(repo, token) {
  var resp = UrlFetchApp.fetch("https://api.github.com/repos/" + repo, {
    method: "get",
    headers: {
      "Authorization": "Bearer " + token,
      "Accept": "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "OfflineJudge-AppsScript/1.0"
    },
    muteHttpExceptions: true
  });
  var code = resp.getResponseCode();
  if (code !== 200) {
    return { ok: false, canPush: false, message: "HTTP " + code + ": " + resp.getContentText() };
  }
  var data = JSON.parse(resp.getContentText());
  var perms = data.permissions || {};
  return { ok: true, canPush: Boolean(perms.push), message: "OK" };
}

function writeGuideTab_(ss, formUrl, editUrl, sheetUrl, repo) {
  var guide = ensureTab_(ss, "Hướng dẫn");
  guide.clearContents();
  guide.getRange(1, 1, 6, 2).setValues([
    ["Thông tin hệ thống", "Giá trị"],
    ["Link Google Form gửi cho thí sinh", formUrl],
    ["Link chỉnh sửa Google Form (giáo viên)", editUrl],
    ["Link Google Sheet tổng hợp", sheetUrl],
    ["GitHub Repository chấm bài", repo],
    ["Link xem bảng xếp hạng Web", "https://quannd09.github.io/OfflineJudge/"]
  ]);
  guide.getRange(1, 1, 1, 2).setFontWeight("bold").setBackground("#047857").setFontColor("#ffffff");
  guide.autoResizeColumns(1, 2);
}

function getTargetSpreadsheet_(props) {
  try {
    var active = SpreadsheetApp.getActiveSpreadsheet();
    if (active) return active;
  } catch (e) {}
  var sheetId = props.getProperty("SHEET_ID");
  if (sheetId) return SpreadsheetApp.openById(sheetId);
  throw new Error("Không xác định được Google Sheet.");
}

function ensureTab_(ss, title) {
  var tab = ss.getSheetByName(title);
  if (!tab) tab = ss.insertSheet(title);
  return tab;
}

function findSubmissionSheet_(ss) {
  var skipNames = ["BangDiem", "HuongDan", "Bảng điểm", "Hướng dẫn"];
  var sheets = ss.getSheets();
  for (var i = 0; i < sheets.length; i++) {
    var sh = sheets[i];
    if (skipNames.indexOf(sh.getName()) >= 0) continue;
    if (sh.getLastRow() < 1 || sh.getLastColumn() < 1) continue;
    var headers = sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0];
    var map = mapSheetHeaders_(headers);
    if (map.user_id >= 0 && map.problem_id >= 0 && map.source_code >= 0) {
      return sh;
    }
  }
  return null;
}

function mapSheetHeaders_(headers) {
  var map = {
    submitted_at: -1,
    user_id: -1,
    full_name: -1,
    group: -1,
    problem_id: -1,
    language: -1,
    source_code: -1
  };
  for (var i = 0; i < headers.length; i++) {
    var h = String(headers[i] || "").toLowerCase().trim();
    if (!h) continue;
    if (map.submitted_at < 0 && (h.indexOf("timestamp") >= 0 || h.indexOf("dấu thời gian") >= 0 || h.indexOf("dau thoi gian") >= 0 || h.indexOf("submitted_at") >= 0)) {
      map.submitted_at = i;
    } else if (map.user_id < 0 && (h.indexOf("user_id") >= 0 || h.indexOf("mã học sinh") >= 0 || h.indexOf("ma hoc sinh") >= 0)) {
      map.user_id = i;
    } else if (map.full_name < 0 && (h.indexOf("full_name") >= 0 || h.indexOf("họ và tên") >= 0 || h.indexOf("ho va ten") >= 0 || h.indexOf("họ tên") >= 0)) {
      map.full_name = i;
    } else if (map.group < 0 && (h.indexOf("group") >= 0 || h.indexOf("lớp") >= 0 || h.indexOf("lop") >= 0 || h.indexOf("nhóm") >= 0)) {
      map.group = i;
    } else if (map.problem_id < 0 && (h.indexOf("problem_id") >= 0 || h.indexOf("mã bài") >= 0 || h.indexOf("ma bai") >= 0)) {
      map.problem_id = i;
    } else if (map.language < 0 && (h.indexOf("language") >= 0 || h.indexOf("ngôn ngữ") >= 0 || h.indexOf("ngon ngu") >= 0)) {
      map.language = i;
    } else if (map.source_code < 0 && (h.indexOf("source_code") >= 0 || h.indexOf("mã nguồn") >= 0 || h.indexOf("ma nguon") >= 0)) {
      map.source_code = i;
    }
  }
  return map;
}

function bytesToHex_(bytes) {
  var out = "";
  for (var i = 0; i < bytes.length; i++) {
    var b = bytes[i] & 0xff;
    out += (b < 16 ? "0" : "") + b.toString(16);
  }
  return out;
}

function notify_(msg) {
  Logger.log(msg);
  try {
    SpreadsheetApp.getUi().alert(msg);
  } catch (e) {
    // Trigger background execution has no UI
  }
}
