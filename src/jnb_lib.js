// 점프 앤 범프 웹 빌드용 JS 함수(emcc --js-library). GPL 2.0 이상.
// jnb_js_wait: 게임이 프레임 경계에서 멈추고(Asyncify) 페이지로 돌아간다.
// 페이지가 Module.__jnbWake()를 부르면 바로(동기적으로) 다음 프레임 경계까지 돈다.
addToLibrary({
  jnb_js_wait__async: true,
  jnb_js_wait: function () {
    return Asyncify.handleSleep(function (wakeUp) { Module["__jnbWake"] = wakeUp; });
  },
});
