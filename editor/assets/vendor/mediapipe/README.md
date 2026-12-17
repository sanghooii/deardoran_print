# MediaPipe Tasks Vision (얼굴 찾기) — 편집기에 함께 배포하는 사본

- 패키지: `@mediapipe/tasks-vision` 1.4.0 (npm) — `vision_bundle.mjs`, `wasm/vision_wasm_internal.{js,wasm}`, LICENSE, NOTICE
- 모델: `blaze_face_full_range.tflite` (Google MediaPipe 모델 저장소, face_detector/blaze_face_full_range/float16/latest)
- 라이선스: Apache License 2.0 (LICENSE, NOTICE 참고)
- 쓰는 곳: `editor/assets/facefit.js` — 사진을 올릴 때만 불러온다. 얼굴 찾기는 고객 휴대폰 안에서만 하고, 사진을 다른 곳으로 보내지 않는다.
- 외부 CDN 을 쓰지 않는 이유: 편집기 사이트만으로 동작하게(차단·장애·추적 걱정 없이) 하려고.
