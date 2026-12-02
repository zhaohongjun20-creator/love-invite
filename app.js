// app.js —— 约会小软件 · 二次元版
const STORAGE_KEY = 'love_date_plan';
const cloudApi = require('./utils/cloud.js');

App({
  globalData: {
    plan: null,           // 当前约会计划 { time, place, act, note, date, createdAt }
    charName: '小桃'      // 二次元角色昵称
  },

  onLaunch() {
    // 尽早初始化云开发（失败不影响启动，invite.js 里有离线兜底）
    cloudApi.init();
    try {
      const character = require('./utils/character.js');
      this.globalData.charName = character.getCharacter().name;
    } catch (e) {}
    // 恢复上一次的约会计划（用于封面倒计时）
    try {
      const plan = wx.getStorageSync(STORAGE_KEY);
      if (plan) this.globalData.plan = plan;
    } catch (e) {}
  },

  savePlan(plan) {
    this.globalData.plan = plan;
    try { wx.setStorageSync(STORAGE_KEY, plan); } catch (e) {}
  },

  clearPlan() {
    this.globalData.plan = null;
    try { wx.removeStorageSync(STORAGE_KEY); } catch (e) {}
  }
});
