import init from "./app.js";

init().catch((error) => {
  const pill = document.getElementById("core-pill");
  if (pill) {
    pill.className = "pill error";
    pill.textContent = "页面初始化失败";
  }
  const detail = document.getElementById("core-detail");
  if (detail) {
    detail.textContent = String(error && error.message ? error.message : error);
  }
});
