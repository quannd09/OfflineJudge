/**
 * OfflineJudge - Google Form + Google Sheets -> GitHub Actions Integration
 *
 * Cach dung nhanh (1 lan cai dat):
 * 1. Tao mot Google Sheet moi tren Google Drive.
 * 2. Vao Tien ich mo rong -> Apps Script, dan toan bo file nay vao Code.gs va bam Luu.
 * 3. Chon ham createSubmissionFormAndSheet -> bam Chay -> cap quyen.
 * 4. Quay lai Google Sheet (bam F5 neu can), chon menu OfflineJudge -> Cai dat GitHub Token & Repo.
 */

var DEFAULT_REPO = "quannd09/OfflineJudge";
var DEFAULT_BRANCH = "main";
var DEFAULT_PROBLEMS = ["APLUSB", "ARRAY_SUM", "FLOAT_AVG"];
var DEFAULT_LANGUAGES = ["cpp", "c", "py"];

function onOpen() {
  try {
    SpreadsheetApp.getUi()
      .createMenu("OfflineJudge")
      .addItem("Tao Google Form nop bai (lan dau)", "createSubmissionFormAndSheet")
      .addSeparator()
      .addItem("Cai dat GitHub Token & Repo", "configureGitHubSettings")
      .addItem("Day bai moi len GitHub cham ngay", "pushNewSubmissionsToGitHub")
      .addItem("Cap nhat bang diem tu GitHub", "pullLeaderboardToSheet")
      .addSeparator()
      .addItem("Bat tu dong cham moi 5 phut", "installAutoSyncTrigger")
      .addItem("Tat tu dong cham", "removeAutoSyncTrigger")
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
    ss = SpreadsheetApp.create("OfflineJudge - Danh sach bai nop");
  }

  var form = FormApp.create("Nop bai lap trinh - OfflineJudge");
  form.setDescription(
    "Dien day du thong tin va dan ma nguon bai lam. He thong se tu dong chuyen ve Google Sheet va cham tren GitHub."
  );
  form.setCollectEmail(false);

  form.addTextItem()
    .setTitle("Ma hoc sinh (user_id)")
    .setHelpText("Chi dung chu cai, so, dau gach duoi (_) hoac gach ngang (-). Vi du: hs001")
    .setRequired(true);

  form.addTextItem()
    .setTitle("Ho va ten (full_name)")
    .setHelpText("Vi du: Nguyen Minh Anh")
    .setRequired(true);

  form.addTextItem()
    .setTitle("Lop / Nhom (group)")
    .setHelpText("Vi du: 11A1")
    .setRequired(false);

  var probItem = form.addListItem();
  probItem.setTitle("Ma bai tap (problem_id)").setRequired(true);
  probItem.setChoiceValues(DEFAULT_PROBLEMS);

  var langItem = form.addListItem();
  langItem.setTitle("Ngon ngu (language)").setRequired(true);
  langItem.setChoiceValues(DEFAULT_LANGUAGES);

  form.addParagraphTextItem()
    .setTitle("Ma nguon (source_code)")
    .setHelpText("Dan toan bo code C++, C hoac Python vao day.")
    .setRequired(true);

  form.setDestination(FormApp.DestinationType.SPREADSHEET, ss.getId());
  SpreadsheetApp.flush();

  var formUrl = form.getPublishedUrl();
  var editUrl = form.getEditUrl();
  var sheetUrl = ss.getUrl();

  props.setProperty("FORM_URL", formUrl);
  props.setProperty("FORM_EDIT_URL", editUrl);
  props.setProperty("SHEET_ID", ss.getId());
  if (!props.getProperty("GITHUB_REPO")) {
    props.setProperty("GITHUB_REPO", DEFAULT_REPO);
  }
  if (!props.getProperty("GITHUB_BRANCH")) {
    props.setProperty("GITHUB_BRANCH", DEFAULT_BRANCH);
  }

  ensureTab_(ss, "BangDiem");
  var guide = ensureTab_(ss, "HuongDan");
  guide.clearContents();
  guide.getRange(1, 1, 6, 2).setValues([
    ["Thong tin he thong", "Gia tri"],
    ["Link Google Form gui cho thi sinh", formUrl],
    ["Link chinh sua Google Form (giao vien)", editUrl],
    ["Link Google Sheet tong hop", sheetUrl],
    ["GitHub Repository cham bai", props.getProperty("GITHUB_REPO")],
    ["Link xem bang xep hang Web", "https://quannd09.github.io/OfflineJudge/"]
  ]);
  guide.getRange(1, 1, 1, 2).setFontWeight("bold").setBackground("#047857").setFontColor("#ffffff");
  guide.autoResizeColumns(1, 2);

  Logger.log("Link Google Form (gui cho thi sinh): " + formUrl);
  Logger.log("Link Google Sheet: " + sheetUrl);

  try {
    SpreadsheetApp.getUi().alert(
      "Da tao Google Form va lien ket Sheet thanh cong!\n\n" +
      "Link gui cho thi sinh:\n" + formUrl + "\n\n" +
      "Link nay cung da duoc luu trong tab HuongDan."
    );
  } catch (e) {
    // Running from script editor without active UI
  }
  return formUrl;
}

function configureGitHubSettings() {
  var ui = SpreadsheetApp.getUi();
  var props = PropertiesService.getScriptProperties();

  var repoResp = ui.prompt(
    "Cau hinh GitHub Repo",
    "Nhap owner/repo (mac dinh: " + (props.getProperty("GITHUB_REPO") || DEFAULT_REPO) + "):",
    ui.ButtonSet.OK_CANCEL
  );
  if (repoResp.getSelectedButton() !== ui.Button.OK) return;
  var repo = (repoResp.getResponseText() || props.getProperty("GITHUB_REPO") || DEFAULT_REPO).trim();

  var branchResp = ui.prompt(
    "Cau hinh Nhanh Git",
    "Nhap ten nhanh (mac dinh: " + (props.getProperty("GITHUB_BRANCH") || DEFAULT_BRANCH) + "):",
    ui.ButtonSet.OK_CANCEL
  );
  if (branchResp.getSelectedButton() !== ui.Button.OK) return;
  var branch = (branchResp.getResponseText() || props.getProperty("GITHUB_BRANCH") || DEFAULT_BRANCH).trim();

  var tokenResp = ui.prompt(
    "Cau hinh GitHub Token",
    "Dan Fine-grained PAT (quyen Contents: Read and write cho repo " + repo + "). De trong neu muon giu token cu:",
    ui.ButtonSet.OK_CANCEL
  );
  if (tokenResp.getSelectedButton() !== ui.Button.OK) return;
  var token = tokenResp.getResponseText().trim();

  props.setProperty("GITHUB_REPO", repo);
  props.setProperty("GITHUB_BRANCH", branch);
  if (token) {
    props.setProperty("GITHUB_TOKEN", token);
  }
  ui.alert("Da luu cau hinh GitHub cho repo: " + repo + " (" + branch + ").");
}

function pushNewSubmissionsToGitHub() {
  var props = PropertiesService.getScriptProperties();
  var repo = props.getProperty("GITHUB_REPO") || DEFAULT_REPO;
  var branch = props.getProperty("GITHUB_BRANCH") || DEFAULT_BRANCH;
  var token = props.getProperty("GITHUB_TOKEN") || "";

  if (!token) {
    notify_("Chua co GITHUB_TOKEN. Hay vao menu OfflineJudge -> Cai dat GitHub Token & Repo.");
    return;
  }

  var ss = getTargetSpreadsheet_(props);
  var sheet = findSubmissionSheet_(ss);
  if (!sheet) {
    notify_("Chua tim thay sheet chua cau tra loi Form (co cot user_id / Ma hoc sinh).");
    return;
  }

  var lastRow = sheet.getLastRow();
  var lastSynced = parseInt(props.getProperty("LAST_SYNCED_ROW") || "1", 10);
  if (lastRow <= lastSynced) {
    notify_("Khong co bai nop moi nao ke tu lan day truoc (dong " + lastSynced + ").");
    return;
  }

  var lastCol = sheet.getLastColumn();
  var headers = sheet.getRange(1, 1, 1, lastCol).getValues()[0];
  var colIdx = mapSheetHeaders_(headers);
  if (colIdx.user_id < 0 || colIdx.problem_id < 0 || colIdx.source_code < 0) {
    notify_("Sheet thieu cot bat buoc (user_id, problem_id, source_code).");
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
    notify_("Cac dong moi deu trong, khong co bai nop hop le de day.");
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
    throw new Error("GitHub API loi (" + code + "): " + resp.getContentText());
  }

  props.setProperty("LAST_SYNCED_ROW", String(lastRow));
  notify_(
    "Da day " + submissions.length + " bai nop moi len " + repo + " (" + remotePath + ").\n" +
    "GitHub Actions se cham xong sau khoang 20-40 giay."
  );
}

function pullLeaderboardToSheet() {
  var props = PropertiesService.getScriptProperties();
  var repo = props.getProperty("GITHUB_REPO") || DEFAULT_REPO;
  var branch = props.getProperty("GITHUB_BRANCH") || DEFAULT_BRANCH;
  var token = props.getProperty("GITHUB_TOKEN") || "";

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
      throw new Error("Khong doc duoc leaderboard.json (" + resp.getResponseCode() + "): " + resp.getContentText());
    }
    var meta = JSON.parse(resp.getContentText());
    var decodedBytes = Utilities.base64Decode(meta.content.replace(/\s/g, ""));
    lb = JSON.parse(Utilities.newBlob(decodedBytes).getDataAsString("UTF-8"));
  } else {
    var rawUrl = "https://raw.githubusercontent.com/" + repo + "/" + encodeURIComponent(branch) + "/results/leaderboard.json";
    var rawResp = UrlFetchApp.fetch(rawUrl, { muteHttpExceptions: true });
    if (rawResp.getResponseCode() !== 200) {
      throw new Error("Khong doc duoc leaderboard.json (" + rawResp.getResponseCode() + "). Hay cai dat GITHUB_TOKEN neu la repo private.");
    }
    lb = JSON.parse(rawResp.getContentText());
  }

  var ss = getTargetSpreadsheet_(props);
  var sheet = ensureTab_(ss, "BangDiem");
  sheet.clearContents();

  var problems = lb.problems || [];
  var headers = ["Hang", "Ma thi sinh", "Ho va ten", "Lop/Nhom", "Tong diem", "Bai AC", "So lan nop", "Ti le AC (%)", "Thoi gian (ms)"];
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

  notify_("Da cap nhat bang diem (" + users.length + " thi sinh) vao tab BangDiem.");
}

function installAutoSyncTrigger() {
  removeAutoSyncTrigger_(true);
  ScriptApp.newTrigger("pushNewSubmissionsToGitHub")
    .timeBased()
    .everyMinutes(5)
    .create();
  notify_("Da bat tu dong day bai nop moi len GitHub moi 5 phut.");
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
    notify_("Da tat tu dong dong bo.");
  }
}

function getTargetSpreadsheet_(props) {
  try {
    var active = SpreadsheetApp.getActiveSpreadsheet();
    if (active) return active;
  } catch (e) {}
  var sheetId = props.getProperty("SHEET_ID");
  if (sheetId) return SpreadsheetApp.openById(sheetId);
  throw new Error("Khong xac dinh duoc Google Sheet.");
}

function ensureTab_(ss, title) {
  var tab = ss.getSheetByName(title);
  if (!tab) tab = ss.insertSheet(title);
  return tab;
}

function findSubmissionSheet_(ss) {
  var sheets = ss.getSheets();
  for (var i = 0; i < sheets.length; i++) {
    var sh = sheets[i];
    if (sh.getName() === "BangDiem" || sh.getName() === "HuongDan") continue;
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
