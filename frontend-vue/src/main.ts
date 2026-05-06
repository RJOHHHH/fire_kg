import { createApp } from 'vue'
import { createPinia } from 'pinia'
import {
  ElBreadcrumb,
  ElBreadcrumbItem,
  ElButton,
  ElCollapse,
  ElCollapseItem,
  ElDialog,
  ElEmpty,
  ElInput,
  ElLoadingDirective,
  ElOption,
  ElProgress,
  ElRadioButton,
  ElRadioGroup,
  ElSelect,
  ElSlider,
  ElSwitch,
  ElTabPane,
  ElTable,
  ElTableColumn,
  ElTabs,
  ElTag,
  ElUpload,
} from 'element-plus'
import {
  ChatDotRound,
  Connection,
  Cpu,
  DataBoard,
  Document,
  Odometer,
  Setting,
  Share,
  Tickets,
  UploadFilled,
} from '@element-plus/icons-vue'
import 'element-plus/es/components/breadcrumb/style/css'
import 'element-plus/es/components/button/style/css'
import 'element-plus/es/components/collapse/style/css'
import 'element-plus/es/components/dialog/style/css'
import 'element-plus/es/components/empty/style/css'
import 'element-plus/es/components/input/style/css'
import 'element-plus/es/components/loading/style/css'
import 'element-plus/es/components/message/style/css'
import 'element-plus/es/components/message-box/style/css'
import 'element-plus/es/components/option/style/css'
import 'element-plus/es/components/progress/style/css'
import 'element-plus/es/components/radio-button/style/css'
import 'element-plus/es/components/radio-group/style/css'
import 'element-plus/es/components/select/style/css'
import 'element-plus/es/components/slider/style/css'
import 'element-plus/es/components/switch/style/css'
import 'element-plus/es/components/table/style/css'
import 'element-plus/es/components/tabs/style/css'
import 'element-plus/es/components/tag/style/css'
import 'element-plus/es/components/upload/style/css'
import './styles/global.css'

import App from './App.vue'
import router from './router'

const app = createApp(App)
app.use(createPinia())
app.use(router)

app.component('ElBreadcrumb', ElBreadcrumb)
app.component('ElBreadcrumbItem', ElBreadcrumbItem)
app.component('ElButton', ElButton)
app.component('ElCollapse', ElCollapse)
app.component('ElCollapseItem', ElCollapseItem)
app.component('ElDialog', ElDialog)
app.component('ElEmpty', ElEmpty)
app.component('ElInput', ElInput)
app.component('ElOption', ElOption)
app.component('ElProgress', ElProgress)
app.component('ElRadioButton', ElRadioButton)
app.component('ElRadioGroup', ElRadioGroup)
app.component('ElSelect', ElSelect)
app.component('ElSlider', ElSlider)
app.component('ElSwitch', ElSwitch)
app.component('ElTabPane', ElTabPane)
app.component('ElTable', ElTable)
app.component('ElTableColumn', ElTableColumn)
app.component('ElTabs', ElTabs)
app.component('ElTag', ElTag)
app.component('ElUpload', ElUpload)
app.directive('loading', ElLoadingDirective)

app.component('ChatDotRound', ChatDotRound)
app.component('Connection', Connection)
app.component('Cpu', Cpu)
app.component('DataBoard', DataBoard)
app.component('Document', Document)
app.component('Odometer', Odometer)
app.component('Setting', Setting)
app.component('Share', Share)
app.component('Tickets', Tickets)
app.component('UploadFilled', UploadFilled)

app.mount('#app')
