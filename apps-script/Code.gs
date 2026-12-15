// 디어도란 편집기 → 구글 드라이브 '디어도란 주문' 폴더 저장 (Apps Script 웹 앱)
// 배포 중인 원본을 2026-12-15 사용자가 붙여넣어 그대로 보관한 사본입니다.
// 편집기(editor/assets/app.js)의 SUBMIT_URL 이 이 웹 앱을 호출합니다.
// 수정할 때는 이 파일을 먼저 고친 뒤 Apps Script 편집기에 붙여넣고 '배포 관리 → 새 버전'으로 배포하세요.
//
// 2026-12-15 변경: 달력 편집기(editor/calendar.html)가 보내는 calendarJson 을 '달력주문.json' 으로 저장.
//   카드 편집기는 calendarJson 을 보내지 않으므로 동작이 그대로다. 크기는 200KB 로 제한.

const PARENT_FOLDER_ID = '1dQwJIZJpREDbSqWWDRmGZTkfomM_uiyi';

function jsonOut(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

function doPost(e) {
  try {
    const data = JSON.parse(e.postData.contents);
    if (data.mode === 'init') {
      const hasCalendar = typeof data.calendarJson === 'string' && data.calendarJson.length < 200000;
      if (hasCalendar) JSON.parse(data.calendarJson);   // 깨진 JSON 이면 폴더를 만들기 전에 실패로 알림
      const parent = DriveApp.getFolderById(PARENT_FOLDER_ID);
      if (parent.getFoldersByName(data.orderNo).hasNext()) {
        return jsonOut({ ok: false, code: 'duplicate' });
      }
      const folder = parent.createFolder(data.orderNo);
      folder.createFile('주문정보.txt', data.infoText || '', MimeType.PLAIN_TEXT);
      let calendarSaved = false;
      if (hasCalendar) {
        folder.createFile('달력주문.json', data.calendarJson, 'application/json');
        calendarSaved = true;
      }
      return jsonOut({ ok: true, folderId: folder.getId(), orderNo: data.orderNo, calendarSaved: calendarSaved });
    }
    if (data.mode === 'photo') {
      const folder = DriveApp.getFolderById(data.folderId);
      const bytes = Utilities.base64Decode(data.base64);
      const blob = Utilities.newBlob(bytes, data.mimeType || 'image/jpeg', data.fileName);
      const file = folder.createFile(blob);
      return jsonOut({ ok: true, fileId: file.getId() });
    }
    return jsonOut({ ok: false, error: 'unknown_mode' });
  } catch (err) {
    return jsonOut({ ok: false, error: String(err) });
  }
}
