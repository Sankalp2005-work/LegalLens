/** Fine engraved lines framing the search field. The center stays clear of the type. */
export function Contours() {
  return <svg className="contours" viewBox="0 0 1440 600" preserveAspectRatio="none"
    fill="none" aria-hidden="true">
    <defs>
      <linearGradient id="fade">
        <stop stopColor="#158373" stopOpacity=".48"/>
        <stop offset=".27" stopColor="#158373" stopOpacity="0"/>
        <stop offset=".73" stopColor="#158373" stopOpacity="0"/>
        <stop offset="1" stopColor="#158373" stopOpacity=".48"/>
      </linearGradient>
    </defs>
    <g stroke="url(#fade)" strokeWidth=".9">
      {Array.from({length: 40}, (_, i) => <path key={i} d={`
        M -20 ${110 + i*10}
        C ${125+i*4} ${120+i*4}, ${50+i*4} ${386+i*5}, ${355+i*3} ${341+i*6}
        S 730 580, 980 440
        M 1460 ${90+i*10}
        C ${1260-i*2} ${230+i*3}, ${1450-i*6} ${322+i*6}, ${1130-i*4} ${375+i*4}
        S 830 490, 620 520`}/>)}
    </g>
    <g stroke="#409889" strokeWidth="1.2">
      {[[88,127], [248,287], [153,502], [1190,208], [1355,374], [1253,518]].map(([x,y]) =>
        <path key={x} d={`M${x-5} ${y}h10m-5 -5v10`}/>)}
    </g>
  </svg>;
}
