declare module 'nprogress' {
  interface NProgress {
    start(): void
    done(): void
    configure(options: Partial<{ minimum: number; speed: number; showSpinner: boolean }>): void
  }
  const nprogress: NProgress
  export default nprogress
}
