<template>
  <div class="page-shell narrow">
    <section class="not-found panel">
      <div class="panel-inner not-found-inner">
        <span class="page-kicker">Page Missing</span>
        <div class="not-found-code">404</div>
        <h1>这个页面没有被编入当前工作台。</h1>
        <p>你访问的地址不存在，或者该模块还没有配置到系统导航中。可以返回首页继续进入文档、问答或图谱工作流。</p>
        <div class="not-found-actions">
          <el-button type="primary" @click="$router.push('/dashboard')">返回仪表盘</el-button>
          <el-button plain @click="$router.push('/documents')">去文档工作台</el-button>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.not-found {
  min-height: calc(100vh - 220px);
  display: grid;
  place-items: center;
}

.not-found-inner {
  width: min(100%, 680px);
  display: grid;
  justify-items: center;
  text-align: center;
  gap: 16px;
  padding-top: 52px;
  padding-bottom: 52px;
}

.not-found-code {
  color: var(--brand-fire-deep);
  font-size: clamp(4.8rem, 10vw, 7.5rem);
  font-weight: 800;
  letter-spacing: -0.08em;
  line-height: 0.9;
}

.not-found h1 {
  color: var(--text-title);
  font-size: clamp(1.8rem, 4vw, 2.6rem);
  font-weight: 800;
  letter-spacing: -0.05em;
  line-height: 1.08;
}

.not-found p {
  max-width: 560px;
  color: var(--text-secondary);
  font-size: 0.98rem;
  line-height: 1.9;
}

.not-found-actions {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
  justify-content: center;
}
</style>
