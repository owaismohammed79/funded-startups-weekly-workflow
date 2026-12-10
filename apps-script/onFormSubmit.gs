/**
 * Welcome email for a new Google Form subscriber.
 *
 * The Monday pipeline writes a company-only table to LatestReport!A2
 * (fund, startup, website). This script sends that table to the person
 * who just submitted the form. It never forwards a cached founder report.
 *
 * Install (one time, in the form's response spreadsheet):
 * 1. Extensions → Apps Script. Paste this file. Save.
 * 2. If an older onFormSubmit is still there, remove or disable it so
 *    people are not mailed twice, and so the old copy cannot send founder rows.
 * 3. Triggers → Add trigger → sendCompanyDigestOnSubmit →
 *    From spreadsheet → On form submit. Authorize.
 * 4. The form must keep "Collect email addresses" turned on.
 * 5. Optional, recommended if a post might bring a lot of signups:
 *    Project Settings → Script properties
 *      BREVO_API_KEY  = the same key as the GitHub secret
 *      SENDER_EMAIL   = the same sender as the Monday mail (noreply@dev-owais.me)
 *    Without those, the one welcome mail is sent with MailApp (send-only
 *    scope, not GmailApp) from the Google account that owns the sheet.
 *    One recipient per submit, never BCC.
 *
 * Owais is skipped here. He already gets the full founder report on Monday.
 */

var OWNER_EMAILS = {
  "mohammedowais.dev@gmail.com": true
};

function sendCompanyDigestOnSubmit(e) {
  var person = respondent_(e);
  if (!person.email) return;

  var extra = PropertiesService.getScriptProperties().getProperty("OWNER_EMAILS") || "";
  extra.split(",").forEach(function (part) {
    var key = part.trim().toLowerCase();
    if (key) OWNER_EMAILS[key] = true;
  });
  if (OWNER_EMAILS[person.email]) return;

  var sheet = SpreadsheetApp.getActive().getSheetByName("LatestReport");
  var reportDate = sheet ? String(sheet.getRange("A1").getDisplayValue() || "") : "";
  var cached = sheet ? String(sheet.getRange("A2").getDisplayValue() || "") : "";
  var table = founderTable_(cached) ? "" : cached;

  var subject = "Weekly Sourcing Report: Early-Stage Startups";
  var html = "<h2>Hi " + escapeHtml_(person.name) + ",</h2>";
  if (table) {
    html += "<p>You're subscribed. Here is the most recent company list"
      + (reportDate ? " (" + escapeHtml_(reportDate) + ")" : "")
      + ". The next one goes out after the Monday run. "
      + "It names the fund or program and the startup, not founder profiles.</p>";
    html += table;
  } else {
    html += "<p>You're subscribed. The next company list goes out after the Monday run. "
      + "It names the fund or program and the startup, not founder profiles.</p>";
  }

  var props = PropertiesService.getScriptProperties();
  var brevoKey = props.getProperty("BREVO_API_KEY");
  var sender = props.getProperty("SENDER_EMAIL");
  if (brevoKey && sender) {
    sendViaBrevo_(brevoKey, sender, person, subject, html);
  } else {
    MailApp.sendEmail(person.email, subject, "You're subscribed to the weekly sourcing report.", {
      htmlBody: html,
      name: "Sourcing Report"
    });
  }
}

function respondent_(e) {
  var email = "";
  var name = "there";
  try {
    if (e && e.response && e.response.getRespondentEmail) {
      email = e.response.getRespondentEmail() || "";
    }
  } catch (err) {}

  var named = (e && e.namedValues) || {};
  Object.keys(named).forEach(function (key) {
    var value = (named[key] && named[key][0]) || "";
    if (!email && /email/i.test(key) && String(value).indexOf("@") !== -1) email = value;
    if (/^name$/i.test(String(key).trim()) && value) name = value;
  });

  return { email: String(email).trim().toLowerCase(), name: String(name).trim() || "there" };
}

function founderTable_(html) {
  var lower = String(html || "").toLowerCase();
  return lower.indexOf("linkedin profiles") !== -1
    || lower.indexOf("linkedin.com/in/") !== -1
    || lower.indexOf(">confidence<") !== -1;
}

function escapeHtml_(value) {
  return String(value || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function sendViaBrevo_(apiKey, sender, person, subject, html) {
  var response = UrlFetchApp.fetch("https://api.brevo.com/v3/smtp/email", {
    method: "post",
    contentType: "application/json",
    headers: { "api-key": apiKey, accept: "application/json" },
    muteHttpExceptions: true,
    payload: JSON.stringify({
      sender: { name: "Sourcing Report", email: sender },
      to: [{ email: person.email, name: person.name }],
      subject: subject,
      htmlContent: html
    })
  });
  var code = response.getResponseCode();
  if (code !== 200 && code !== 201) {
    throw new Error("Brevo welcome mail failed: " + response.getContentText());
  }
}
