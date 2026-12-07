// Minimal local declaration for @novnc/novnc. The published DefinitelyTyped
// package (@types/novnc__novnc) declares the module at the OLD path
// "@novnc/novnc/lib/rfb" — the installed version's package.json "exports"
// field points bare "@novnc/novnc" at "./core/rfb.js" instead, so those
// types don't apply. This covers only what this project actually uses.

declare module "@novnc/novnc" {
  export interface RFBCredentials {
    username?: string;
    password?: string;
    target?: string;
  }

  export interface RFBOptions {
    shared?: boolean;
    credentials?: RFBCredentials;
    repeaterID?: string;
    wsProtocols?: string[];
  }

  export default class RFB extends EventTarget {
    constructor(target: Element, url: string, options?: RFBOptions);
    disconnect(): void;
    sendCtrlAltDel(): void;
    sendCredentials(credentials: RFBCredentials): void;
    focus(): void;
    blur(): void;
    viewOnly: boolean;
    scaleViewport: boolean;
    resizeSession: boolean;
  }
}
