/// <reference types="vite/client" />

// WASM 파일 ?url 임포트 타입 선언 (vite/client가 기본 제공)
declare module '*.wasm?url' {
  const url: string;
  export default url;
}
