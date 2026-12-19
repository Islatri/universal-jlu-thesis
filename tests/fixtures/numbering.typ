#import "../../lib.typ": jlu-bachelor

#let figure-style = sys.inputs.at("style", default: "chapter")
#let confidential = sys.inputs.at("confidential", default: "false") == "true"
#let fixed-date = datetime(year: 2026, month: 1, day: 2)

#show: jlu-bachelor.with(
  thesis-info: (
    title-cn: "编号回归测试",
    title-en: "Numbering Regression Test",
    author: "测试作者",
    date: fixed-date,
  ),
  figure-options: (numbering-style: figure-style),
  abstract-cn: [中文摘要测试],
  keywords-cn: ("测试",),
  abstract-en: [English abstract],
  keywords-en: ("test",),
  conclusion: [结论测试],
  acknowledgement: [致谢测试],
  commitment-date: fixed-date,
  authorization-date: fixed-date,
  authorization-confidential: confidential,
)

= 绪论

#figure(rect(width: 1cm, height: 1cm), caption: [第一张图]) <fig:first>

#figure(table(columns: 2, [甲], [乙]), caption: [第一张表]) <tab:first>

= 相关工作

#figure(rect(width: 1cm, height: 1cm), caption: [第二张图]) <fig:second>

#figure(table(columns: 2, [丙], [丁]), caption: [第二张表]) <tab:second>
