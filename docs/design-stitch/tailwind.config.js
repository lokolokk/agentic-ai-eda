// Rebuilt from the pasted design system (Stitch's own config file was not downloaded).
const light = {primary:"#004352","on-primary":"#FFFFFF","primary-container":"#0F5C6E","on-primary-container":"#FFFFFF",secondary:"#4B626A","on-secondary":"#FFFFFF","secondary-container":"#CEE7F0","on-secondary-container":"#1D343B",tertiary:"#682C00","tertiary-container":"#8C3D00",error:"#BA1A1A","error-container":"#FFDAD6","on-error-container":"#93000A",background:"#F8F9FB","on-background":"#191C1D",surface:"#F8F9FB","surface-bright":"#FFFFFF","surface-container-lowest":"#FFFFFF","surface-container-low":"#F2F4F5","surface-container":"#ECEEEF","surface-container-high":"#E7E8EA","surface-container-highest":"#E1E3E4","on-surface":"#191C1D","surface-variant":"#DBE4E8","on-surface-variant":"#40484B",outline:"#70787C","outline-variant":"#CBD5E1"};
const size = (s,l,w,t) => [s,{lineHeight:l,fontWeight:w,letterSpacing:t||"0px"}];
tailwind.config = {theme:{extend:{
  colors:{light,verified:"#15803D","on-verified":"#FFFFFF","verified-container":"#DCFCE7","on-verified-container":"#14532D","ai-tag":"#0369A1","ai-tag-container":"#E0F2FE","on-ai-tag-container":"#0C4A6E","user-tag":"#B45309","user-tag-container":"#FEF3C7","on-user-tag-container":"#78350F"},
  fontFamily:{display:["Space Grotesk","sans-serif"],headline:["Space Grotesk","sans-serif"],title:["Geist","sans-serif"],body:["Geist","sans-serif"],label:["Geist","sans-serif"],mono:["Geist Mono","monospace"]},
  fontSize:{"display-lg":size("36px","42px",700,"-0.75px"),"display-lg-mobile":size("28px","34px",700),"headline-lg":size("26px","32px",600,"-0.4px"),"headline-md":size("20px","26px",600),"title-lg":size("16px","22px",600),"title-md":size("14px","20px",600),"body-lg":size("15px","22px",400),"body-md":size("14px","20px",400),"body-sm":size("13px","18px",400),"label-lg":size("13px","18px",500),"label-md":size("12px","16px",500),"label-sm":size("12px","14px",600),"mono-md":size("13px","18px",500),"mono-sm":size("12px","16px",500)},
  spacing:{"gutter-xs":"4px","gutter-sm":"8px","gutter-md":"16px","gutter-lg":"24px","gutter-xl":"32px",section:"28px","page-margin":"24px"},
  borderRadius:{sm:"6px",DEFAULT:"8px",md:"12px",lg:"16px"},
  transitionDuration:{"state-change":"100ms","surface-enter":"200ms"},
  transitionTimingFunction:{"state-change":"ease-out","surface-enter":"cubic-bezier(0.2,0,0,1)"},
}}};
