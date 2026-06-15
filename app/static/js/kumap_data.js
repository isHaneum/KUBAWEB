// ============================================================
// KUMAP DATA - Building Data & Category Config
// Coordinates verified via OpenStreetMap Overpass API + Kakao Places
// ============================================================

var KU_CAT_COLORS = {
    landmark: '#8B2635', academic: '#2196F3', library: '#9C27B0', food: '#FF9800',
    cafe: '#795548', store: '#607D8B', facility: '#00BCD4', sports: '#4CAF50',
    medical: '#F44336', dormitory: '#3F51B5', research: '#009688'
};

var KU_CAT_LABELS = {
    academic: 'Academic', library: 'Library', food: 'Food', cafe: 'Cafe', store: 'Store',
    facility: 'Facility', landmark: 'Landmark', sports: 'Sports',
    medical: 'Medical', dormitory: 'Dormitory', research: 'Research'
};

// Anam Station coords (default reference point)
var ANAM_STN = { lat: 37.5862, lng: 127.0298 };
// Campus center (adjusted to show full campus incl. Aegineung)
var KU_CENTER = { lat: 37.5885, lng: 127.0300 };

var KU_BUILDINGS = [
    // ===== Landmark =====
    {name:"Main Gate (정문)", nameKr:"정문", cat:"landmark", desc:"The iconic main entrance of Korea University. A must-visit photo spot!", walkTime:"4 min", lat:37.5882, lng:127.0342, kakao:"https://map.kakao.com/link/map/고려대학교 정문,37.5882,127.0342", directions:"From Anam Station Exit 2, walk straight ahead about 300m. The main gate with the large stone pillars will be directly in front of you."},
    {name:"Inchon Memorial Hall", nameKr:"인촌기념관", num:"133", cat:"landmark", desc:"Named after the university founder Kim Seong-su. Grand lecture hall and event space.", walkTime:"6 min", lat:37.5897, lng:127.0308, kakao:"https://map.kakao.com/link/map/인촌기념관,37.5897,127.0308", directions:"From the Main Gate, walk up the main road. Pass the Grand Auditorium on your left and take the left fork at the plaza. Inchon Memorial Hall is on the left side."},
    {name:"Central Plaza", nameKr:"중앙광장", num:"141", cat:"landmark", desc:"The heart of campus! Events, food trucks, and student activities gather here.", walkTime:"7 min", lat:37.5898, lng:127.0322, kakao:"https://map.kakao.com/link/map/고려대 중앙광장,37.5898,127.0322", directions:"From the Main Gate, walk straight up the main road for about 5 minutes. The Central Plaza is the large open area with the student cafeteria (학생식당) building on the left."},
    {name:"Tiger Statue (호상)", nameKr:"호상 (고려대 호랑이상)", cat:"landmark", desc:"The iconic tiger statue symbolizing KU spirit and pride.", walkTime:"5 min", lat:37.5893, lng:127.0318, kakao:"https://map.kakao.com/link/map/호상,37.5893,127.0318"},
    {name:"Hana Square", nameKr:"하나스퀘어 (한투스퀘어)", num:"247", cat:"landmark", desc:"Modern multipurpose building with shops, cafes, and student services.", walkTime:"3 min", lat:37.5876, lng:127.0319, kakao:"https://map.kakao.com/link/map/하나스퀘어,37.5876,127.0319", directions:"From Anam Station Exit 2, walk straight about 200m toward the Main Gate. Hana Square is the modern building on your right, just before the Main Gate."},
    {name:"Tiger Plaza", nameKr:"타이거플라자", cat:"landmark", desc:"A lively area near the back gate with shops and restaurants.", walkTime:"2 min", lat:37.5867, lng:127.0303, kakao:"https://map.kakao.com/link/map/타이거플라자,37.5867,127.0303", directions:"From Anam Station Exit 1, walk about 100m. Tiger Plaza is the commercial building complex right next to the station, near the Back Gate."},
    {name:"KU Museum", nameKr:"고려대학교 박물관", cat:"landmark", desc:"Exhibits Korean cultural artifacts and university history.", walkTime:"6 min", lat:37.5893, lng:127.0312, kakao:"https://map.kakao.com/link/map/고려대학교 박물관,37.5893,127.0312"},
    {name:"KU Memorial Hall", nameKr:"기념관 (4.18 기념관)", num:"137", cat:"landmark", desc:"Commemorates the April 18th student movement.", walkTime:"4 min", lat:37.5886, lng:127.0335, kakao:"https://map.kakao.com/link/map/4.18기념관,37.5886,127.0335"},
    {name:"Kim Yanghyun Hall (Grand Auditorium)", nameKr:"김양현홀 (대강당)", num:"106", cat:"landmark", desc:"Korea University's Grand Auditorium, officially named Kim Yanghyun Hall (김양현홀). Built in 1935, it is a registered cultural heritage site and one of the oldest Western-style buildings on campus. Used for major university ceremonies including entrance and graduation ceremonies, concerts, and large-scale events. The iconic red-brick building is a symbol of KU's tradition and history.", walkTime:"4 min", lat:37.5890, lng:127.0320, kakao:"https://map.kakao.com/link/map/김양현홀,37.5890,127.0320", directions:"From Anam Station Exit 2, walk straight up the main road toward the campus. Enter through the Main Gate (정문) and walk straight ahead. Kim Yanghyun Hall (the Grand Auditorium) is the large red-brick building on your left, right before the Central Plaza. About 4-5 minutes walk from the Main Gate."},
    // ===== Academic =====
    {name:"CJ Law Hall", nameKr:"CJ법학관", num:"150", cat:"academic", desc:"College of Law. International Moot Court competitions happen here.", walkTime:"8 min", lat:37.5912, lng:127.0336, kakao:"https://map.kakao.com/link/map/CJ법학관,37.5912,127.0336"},
    {name:"Political Science Bldg", nameKr:"정경관", num:"131", cat:"academic", desc:"College of Political Science & Economics.", walkTime:"3 min", lat:37.5893, lng:127.0296, kakao:"https://map.kakao.com/link/map/정경관,37.5893,127.0296"},
    {name:"Business School (경영본관)", nameKr:"경영본관", num:"115", cat:"academic", desc:"Business School main building.", walkTime:"9 min", lat:37.5905, lng:127.0351, kakao:"https://map.kakao.com/link/map/경영본관,37.5905,127.0351"},
    {name:"Hyundai Motor Business Hall", nameKr:"현대자동차 경영관 (신관)", num:"151", cat:"academic", desc:"New Business School. Modern lecture halls and study rooms.", walkTime:"9 min", lat:37.5908, lng:127.0353, kakao:"https://map.kakao.com/link/map/현대자동차 경영관,37.5908,127.0353"},
    {name:"Liberal Arts Bldg", nameKr:"문과대학 (문대)", num:"103", cat:"academic", desc:"College of Liberal Arts.", walkTime:"7 min", lat:37.5899, lng:127.0315, kakao:"https://map.kakao.com/link/map/문과대학,37.5899,127.0315"},
    {name:"Education Hall", nameKr:"교육관 (사범대학 신관)", num:"110", cat:"academic", desc:"College of Education.", walkTime:"10 min", lat:37.5915, lng:127.0348, kakao:"https://map.kakao.com/link/map/교육관,37.5915,127.0348"},
    {name:"Life Science Bldg (동원관)", nameKr:"생명과학관 동관", num:"245", cat:"academic", desc:"College of Life Sciences East Wing.", walkTime:"6 min", lat:37.5855, lng:127.0281, kakao:"https://map.kakao.com/link/map/생명과학관,37.5855,127.0281"},
    {name:"Science Bldg (이학관)", nameKr:"이학관 (아산이학관)", num:"242", cat:"academic", desc:"College of Science. Located in Aegineung area.", walkTime:"8 min", lat:37.5852, lng:127.0253, kakao:"https://map.kakao.com/link/map/이학관,37.5852,127.0253"},
    {name:"Engineering Bldg (공학관)", nameKr:"공학관 (공대)", num:"240", cat:"academic", desc:"College of Engineering. Labs and lecture halls. Southwest area.", walkTime:"10 min", lat:37.5837, lng:127.0253, kakao:"https://map.kakao.com/link/map/공학관,37.5837,127.0253"},
    {name:"New Engineering Bldg", nameKr:"신공학관", num:"253", cat:"academic", desc:"Newer engineering facilities with cutting-edge labs.", walkTime:"10 min", lat:37.5834, lng:127.0258, kakao:"https://map.kakao.com/link/map/신공학관,37.5834,127.0258"},
    {name:"SK Future Hall", nameKr:"SK미래관", num:"152", cat:"academic", desc:"State-of-the-art building housing the School of Electrical Engineering.", walkTime:"4 min", lat:37.5878, lng:127.0330, kakao:"https://map.kakao.com/link/map/SK미래관,37.5878,127.0330"},
    {name:"Woo Jung Info Hall", nameKr:"우정정보관", num:"251", cat:"academic", desc:"Information & Communication building. Aegineung area.", walkTime:"7 min", lat:37.5851, lng:127.0286, kakao:"https://map.kakao.com/link/map/우정정보관,37.5851,127.0286"},
    {name:"Woodang Hall", nameKr:"우당교양관", num:"108", cat:"academic", desc:"Multipurpose academic building for general education.", walkTime:"3 min", lat:37.5891, lng:127.0308, kakao:"https://map.kakao.com/link/map/우당교양관,37.5891,127.0308"},
    {name:"Aegineung Living Hall", nameKr:"애기능생활관", num:"243", cat:"academic", desc:"Home to Korean Language Center and international programs.", walkTime:"8 min", lat:37.5855, lng:127.0252, kakao:"https://map.kakao.com/link/map/애기능생활관,37.5855,127.0252"},
    {name:"Korean Language Education Bldg", nameKr:"한국어교육관", cat:"academic", desc:"Korean language courses for international students.", walkTime:"6 min", lat:37.5895, lng:127.0341, kakao:"https://map.kakao.com/link/map/한국어교육관,37.5895,127.0341", directions:"From the Main Gate, walk straight and turn right before the Central Plaza. The Korean Language Education Building is on the right side, near the Samsung Hall."},
    {name:"Uncho-Ousang Hall", nameKr:"운초우선교육관", num:"148", cat:"academic", desc:"Classrooms and lecture halls.", walkTime:"5 min", lat:37.5894, lng:127.0332, kakao:"https://map.kakao.com/link/map/운초우선교육관,37.5894,127.0332"},
    {name:"International Studies Hall", nameKr:"국제관", num:"138", cat:"academic", desc:"Division of International Studies. Houses the International Office (국제교류처).", walkTime:"3 min", lat:37.5880, lng:127.0308, kakao:"https://map.kakao.com/link/map/국제관,37.5880,127.0308", directions:"From the Main Gate, enter and look immediately to the left. The International Studies Hall is the first building on the left side after entering the gate."},
    {name:"Media Hall", nameKr:"미디어관", num:"149", cat:"academic", desc:"College of Media and Communication.", walkTime:"5 min", lat:37.5892, lng:127.0312, kakao:"https://map.kakao.com/link/map/미디어관,37.5892,127.0312"},
    {name:"Creative Future Hall", nameKr:"창의관", num:"246", cat:"academic", desc:"Startup incubator and innovation center. Aegineung area.", walkTime:"11 min", lat:37.5831, lng:127.0260, kakao:"https://map.kakao.com/link/map/창의관,37.5831,127.0260"},
    {name:"Psychology Bldg", nameKr:"심리학관", cat:"academic", desc:"Department of Psychology.", walkTime:"4 min", lat:37.5885, lng:127.0308, kakao:"https://map.kakao.com/link/map/심리학관,37.5885,127.0308"},
    {name:"LG-POSCO Hall", nameKr:"LG-POSCO경영관", num:"142", cat:"academic", desc:"Business school lecture hall and seminar rooms.", walkTime:"9 min", lat:37.5907, lng:127.0349, kakao:"https://map.kakao.com/link/map/LG-POSCO경영관,37.5907,127.0349"},
    {name:"Lyceum", nameKr:"라이시움", cat:"academic", desc:"Music and performing arts building.", walkTime:"5 min", lat:37.5887, lng:127.0317, kakao:"https://map.kakao.com/link/map/라이시움,37.5887,127.0317"},
    {name:"West Bldg", nameKr:"서관", cat:"academic", desc:"Administrative offices and classrooms.", walkTime:"6 min", lat:37.5896, lng:127.0314, kakao:"https://map.kakao.com/link/map/서관,37.5896,127.0314"},
    {name:"Centennial Memorial Samsung Hall", nameKr:"백주년기념 삼성관", cat:"academic", desc:"Samsung-sponsored building for lectures and events.", walkTime:"7 min", lat:37.5895, lng:127.0344, kakao:"https://map.kakao.com/link/map/백주년기념삼성관,37.5895,127.0344"},
    {name:"Nursing College", nameKr:"간호대학", num:"352", cat:"academic", desc:"College of Nursing.", walkTime:"9 min", lat:37.5910, lng:127.0343, kakao:"https://map.kakao.com/link/map/간호대학,37.5910,127.0343"},
    {name:"Design & Creative Hall", nameKr:"조형관", cat:"academic", desc:"Art and design studios.", walkTime:"4 min", lat:37.5884, lng:127.0310, kakao:"https://map.kakao.com/link/map/조형관,37.5884,127.0310"},
    {name:"Dongwon Global Leadership Hall", nameKr:"동원글로벌리더십홀", cat:"academic", desc:"Global leadership programs and international seminars.", walkTime:"7 min", lat:37.5902, lng:127.0325, kakao:"https://map.kakao.com/link/map/동원글로벌리더십홀,37.5902,127.0325"},
    {name:"Hana Science Hall A", nameKr:"하나과학관 A동", num:"252", cat:"academic", desc:"Science lecture halls and labs.", walkTime:"8 min", lat:37.5859, lng:127.0252, kakao:"https://map.kakao.com/link/map/하나과학관,37.5859,127.0252"},
    {name:"CJ Food Science Hall", nameKr:"CJ식품과학관", num:"248", cat:"academic", desc:"Food science research and education.", walkTime:"7 min", lat:37.5860, lng:127.0266, kakao:"https://map.kakao.com/link/map/CJ식품과학관,37.5860,127.0266"},
    {name:"College of Education Main Bldg", nameKr:"사범대학본관", num:"105", cat:"academic", desc:"College of Education main building.", walkTime:"9 min", lat:37.5913, lng:127.0345, kakao:"https://map.kakao.com/link/map/사범대학본관,37.5913,127.0345"},
    {name:"College of Law Annex", nameKr:"법학관 (구관)", num:"130", cat:"academic", desc:"Old College of Law building.", walkTime:"8 min", lat:37.5907, lng:127.0332, kakao:"https://map.kakao.com/link/map/법학관구관,37.5907,127.0332"},
    {name:"College of Law", nameKr:"법학관 (신관)", num:"139", cat:"academic", desc:"New College of Law building.", walkTime:"8 min", lat:37.5910, lng:127.0338, kakao:"https://map.kakao.com/link/map/법학관신관,37.5910,127.0338"},
    {name:"College of Science Annex", nameKr:"이학관별관", num:"203", cat:"academic", desc:"College of Science annex building. Aegineung area.", walkTime:"8 min", lat:37.5850, lng:127.0255, kakao:"https://map.kakao.com/link/map/이학관별관,37.5850,127.0255"},
    {name:"Life Science West Bldg", nameKr:"생명과학관 (서관)", num:"208", cat:"academic", desc:"College of Life Sciences & Biotechnology West Building.", walkTime:"6 min", lat:37.5854, lng:127.0278, kakao:"https://map.kakao.com/link/map/생명과학관서관,37.5854,127.0278"},
    {name:"Laboratory Building 2", nameKr:"제2실험관", num:"223", cat:"academic", desc:"Laboratory Building 2. Science experiment facilities.", walkTime:"8 min", lat:37.5845, lng:127.0260, kakao:"https://map.kakao.com/link/map/제2실험관,37.5845,127.0260"},
    {name:"Robot Convergence Bldg", nameKr:"로봇융합관", num:"250", cat:"academic", desc:"Robot convergence research and education building.", walkTime:"8 min", lat:37.5843, lng:127.0255, kakao:"https://map.kakao.com/link/map/로봇융합관,37.5843,127.0255"},
    {name:"JWO IT Education Center", nameKr:"정운오IT교양관", num:"255", cat:"academic", desc:"Jung Woonoh IT & General Education Center. Modern IT lecture halls.", walkTime:"7 min", lat:37.5848, lng:127.0290, kakao:"https://map.kakao.com/link/map/정운오IT교양관,37.5848,127.0290"},
    {name:"College of Medicine Main Bldg", nameKr:"의과대학 본관", num:"351", cat:"medical", desc:"College of Medicine main building.", walkTime:"5 min", lat:37.5882, lng:127.0278, kakao:"https://map.kakao.com/link/map/의과대학본관,37.5882,127.0278"},
    // ===== Library =====
    {name:"Central Library (중앙도서관)", nameKr:"중앙도서관", num:"102", cat:"library", desc:"The main library with vast collection and study rooms. Open late for exam season.", walkTime:"8 min", lat:37.5903, lng:127.0335, kakao:"https://map.kakao.com/link/map/중앙도서관,37.5903,127.0335", directions:"From the Main Gate, go straight past the Grand Auditorium and Central Plaza. Continue uphill past the student cafeteria. The Central Library is the large building at the top of the hill. About 8-10 minutes walk."},
    {name:"Science Library (과학도서관)", nameKr:"과학도서관 (과도)", num:"216", cat:"library", desc:"Science-focused library near the engineering/science buildings.", walkTime:"8 min", lat:37.5846, lng:127.0266, kakao:"https://map.kakao.com/link/map/과학도서관,37.5846,127.0266"},
    {name:"CDL (중앙광장 전자도서관)", nameKr:"중앙광장 전자도서관 (CDL)", cat:"library", desc:"Digital library at Central Plaza. Computers and group study rooms.", walkTime:"7 min", lat:37.5898, lng:127.0322, kakao:"https://map.kakao.com/link/map/CDL 전자도서관,37.5898,127.0322"},
    {name:"Law Library (법학도서관)", nameKr:"해송법학도서관", num:"145", cat:"library", desc:"Law-focused library near CJ Law Hall.", walkTime:"7 min", lat:37.5905, lng:127.0328, kakao:"https://map.kakao.com/link/map/해송법학도서관,37.5905,127.0328"},
    {name:"Sejong Study Room", nameKr:"세종학습실", cat:"library", desc:"Quiet individual study carrels. Very popular during exams!", walkTime:"8 min", lat:37.5904, lng:127.0336, kakao:"https://map.kakao.com/link/map/세종학습실,37.5904,127.0336"},
    // ===== Food =====
    {name:"Student Cafeteria (학생식당)", nameKr:"학생식당", cat:"food", desc:"Affordable meals for students: Korean, Chinese, Japanese, Western options.", walkTime:"7 min", lat:37.5897, lng:127.0320, kakao:"https://map.kakao.com/link/map/학생식당,37.5897,127.0320", directions:"From the Main Gate, walk straight for about 5 minutes. The Student Cafeteria is attached to the Central Plaza area, on the left side of the main path."},
    {name:"Cafeteria (구내식당)", nameKr:"구내식당 (교직원)", cat:"food", desc:"Faculty/staff cafeteria. Open to students too, slightly pricier.", walkTime:"7 min", lat:37.5899, lng:127.0318, kakao:"https://map.kakao.com/link/map/구내식당,37.5899,127.0318"},
    {name:"Subway (서브웨이)", nameKr:"서브웨이", cat:"food", desc:"Freshly made subs and salads. Healthy choice!", walkTime:"3 min", lat:37.5871, lng:127.0320, kakao:"https://map.kakao.com/link/map/서브웨이,37.5871,127.0320"},
    {name:"Isaac Toast (이삭토스트)", nameKr:"이삭토스트", cat:"food", desc:"Korean-style toast chain. Cheap, quick, and delicious!", walkTime:"3 min", lat:37.5870, lng:127.0322, kakao:"https://map.kakao.com/link/map/이삭토스트,37.5870,127.0322"},
    {name:"Gukbap House (국밥집)", nameKr:"국밥집 (참한우곰탕)", cat:"food", desc:"Traditional Korean beef soup restaurant. Perfect winter meal.", walkTime:"3 min", lat:37.5868, lng:127.0318, kakao:"https://map.kakao.com/link/map/참한우곰탕,37.5868,127.0318"},
    {name:"Kimbap Cheonguk (김밥천국)", nameKr:"김밥천국", cat:"food", desc:"Budget Korean diner. Kimbap, ramen, fried rice -- all under 5000 won.", walkTime:"2 min", lat:37.5865, lng:127.0297, kakao:"https://map.kakao.com/link/map/김밥천국,37.5865,127.0297"},
    {name:"Mom's Touch (맘스터치)", nameKr:"맘스터치", cat:"food", desc:"Korean fast food chain famous for crispy chicken burgers.", walkTime:"2 min", lat:37.5867, lng:127.0305, kakao:"https://map.kakao.com/link/map/맘스터치,37.5867,127.0305"},
    {name:"Lotteria (롯데리아)", nameKr:"롯데리아", cat:"food", desc:"Korean fast food chain. Burgers and fried chicken.", walkTime:"4 min", lat:37.5881, lng:127.0340, kakao:"https://map.kakao.com/link/map/롯데리아,37.5881,127.0340"},
    {name:"Dormitory Cafeteria (기숙사식당)", nameKr:"기숙사 식당 (CJ)", cat:"food", desc:"CJ International House cafeteria.", walkTime:"7 min", lat:37.5855, lng:127.0274, kakao:"https://map.kakao.com/link/map/CJ국제사 식당,37.5855,127.0274"},
    {name:"Science Bldg Cafeteria", nameKr:"이공계 식당", cat:"food", desc:"Dining hall near science and engineering buildings.", walkTime:"8 min", lat:37.5850, lng:127.0267, kakao:"https://map.kakao.com/link/map/이공계 식당,37.5850,127.0267"},
    {name:"Hansot (한솥도시락)", nameKr:"한솥도시락", cat:"food", desc:"Affordable Korean lunch box chain.", walkTime:"3 min", lat:37.5870, lng:127.0318, kakao:"https://map.kakao.com/link/map/한솥도시락,37.5870,127.0318"},
    {name:"Noodle Bar (칼국수집)", nameKr:"칼국수집", cat:"food", desc:"Handmade noodle soup restaurant.", walkTime:"3 min", lat:37.5872, lng:127.0325, kakao:"https://map.kakao.com/link/map/칼국수집,37.5872,127.0325"},
    {name:"Tiger Chicken (호랑이 치킨)", nameKr:"호랑이 치킨", cat:"food", desc:"Campus fried chicken. Perfect for late-night study fuel!", walkTime:"3 min", lat:37.5871, lng:127.0322, kakao:"https://map.kakao.com/link/map/호랑이치킨,37.5871,127.0322"},
    {name:"Bibigo (비비고)", nameKr:"비비고", cat:"food", desc:"Modern Korean food chain. Bibimbap, dumplings, and more.", walkTime:"3 min", lat:37.5868, lng:127.0325, kakao:"https://map.kakao.com/link/map/비비고,37.5868,127.0325"},
    // ===== Sports =====
    {name:"Tiger Dome (화정체육관)", nameKr:"화정체육관 (타이거돔)", num:"327", cat:"sports", desc:"Main sports arena. Basketball, volleyball games, and the legendary Ko-Yon games.", walkTime:"10 min", lat:37.5925, lng:127.0249, kakao:"https://map.kakao.com/link/map/화정체육관,37.5925,127.0249", directions:"From the Main Gate, go straight past Central Plaza and the Central Library, then continue north. Or from Anam Station, take Exit 3 and walk uphill along the north side of campus. The dome-shaped arena is at the top."},
    {name:"Green Field (녹지운동장)", nameKr:"녹지운동장", cat:"sports", desc:"Outdoor sports field for soccer, athletics, and events.", walkTime:"9 min", lat:37.5920, lng:127.0260, kakao:"https://map.kakao.com/link/map/녹지운동장,37.5920,127.0260"},
    {name:"Sports and Fitness Center", nameKr:"체육생활관", num:"132", cat:"sports", desc:"Campus gym and fitness center.", walkTime:"10 min", lat:37.5921, lng:127.0259, kakao:"https://map.kakao.com/link/map/체육생활관,37.5921,127.0259"},
    {name:"Swimming Pool", nameKr:"수영장 (체육관)", cat:"sports", desc:"Indoor swimming pool open to students.", walkTime:"10 min", lat:37.5923, lng:127.0253, kakao:"https://map.kakao.com/link/map/고려대 수영장,37.5923,127.0253"},
    {name:"Tennis Courts", nameKr:"테니스장", cat:"sports", desc:"Outdoor tennis courts. Popular in spring and fall.", walkTime:"9 min", lat:37.5918, lng:127.0265, kakao:"https://map.kakao.com/link/map/고려대 테니스장,37.5918,127.0265"},
    {name:"Fitness Center (체력단련실)", nameKr:"체력단련실", cat:"sports", desc:"Campus gym with equipment for students.", walkTime:"10 min", lat:37.5924, lng:127.0251, kakao:"https://map.kakao.com/link/map/체력단련실,37.5924,127.0251"},
    {name:"Ice Rink", nameKr:"아이스링크", cat:"sports", desc:"Indoor ice skating rink. Open for recreational skating.", walkTime:"11 min", lat:37.5934, lng:127.0261, kakao:"https://map.kakao.com/link/map/아이스링크,37.5934,127.0261"},
    // ===== Medical =====
    {name:"KU Anam Hospital", nameKr:"고려대학교 안암병원", cat:"medical", desc:"Full-service university hospital right next to campus.", walkTime:"4 min", lat:37.5871, lng:127.0266, kakao:"https://map.kakao.com/link/map/고대안암병원,37.5871,127.0266", directions:"From Anam Station Exit 1, walk west for about 3 minutes. The large hospital building is visible from the station. Or from the Back Gate, walk south along the main road."},
    {name:"Medical College", nameKr:"의과대학", num:"301", cat:"medical", desc:"KU Medical School campus.", walkTime:"5 min", lat:37.5881, lng:127.0275, kakao:"https://map.kakao.com/link/map/의과대학,37.5881,127.0275"},
    {name:"Campus Health Center", nameKr:"건강센터 (보건소)", cat:"medical", desc:"On-campus clinic for students. General checkups and first aid.", walkTime:"7 min", lat:37.5899, lng:127.0320, kakao:"https://map.kakao.com/link/map/건강센터,37.5899,127.0320"},
    {name:"Dental Center", nameKr:"치과", cat:"medical", desc:"Dental clinic affiliated with the hospital.", walkTime:"4 min", lat:37.5870, lng:127.0262, kakao:"https://map.kakao.com/link/map/고대 치과,37.5870,127.0262"},
    {name:"KU Pharmacy", nameKr:"고대약국", cat:"medical", desc:"Pharmacy near the hospital.", walkTime:"4 min", lat:37.5872, lng:127.0270, kakao:"https://map.kakao.com/link/map/고대약국,37.5872,127.0270"},
    {name:"Counseling Center", nameKr:"학생상담센터", cat:"medical", desc:"Free mental health counseling for KU students.", walkTime:"7 min", lat:37.5899, lng:127.0316, kakao:"https://map.kakao.com/link/map/학생상담센터,37.5899,127.0316"},
    {name:"Eye Clinic", nameKr:"안과", cat:"medical", desc:"Eye clinic near the hospital.", walkTime:"4 min", lat:37.5869, lng:127.0264, kakao:"https://map.kakao.com/link/map/고대안과,37.5869,127.0264"},
    {name:"Rehab Center", nameKr:"재활의학센터", cat:"medical", desc:"Physical therapy and rehabilitation.", walkTime:"4 min", lat:37.5870, lng:127.0265, kakao:"https://map.kakao.com/link/map/재활의학센터,37.5870,127.0265"},
    {name:"Traditional Medicine", nameKr:"한방의원", cat:"medical", desc:"Traditional Korean medicine clinic.", walkTime:"4 min", lat:37.5873, lng:127.0268, kakao:"https://map.kakao.com/link/map/한방의원,37.5873,127.0268"},
    // ===== Dormitory =====
    {name:"CJ International House", nameKr:"CJ국제사", cat:"dormitory", desc:"Main dorm for international students. Close to Aegineung.", walkTime:"6 min", lat:37.5855, lng:127.0270, kakao:"https://map.kakao.com/link/map/CJ국제사,37.5855,127.0270", directions:"From Anam Station Exit 1, walk toward the hospital direction. Pass the Back Gate area and continue south toward Aegineung (애기능). CJ International House is on the left side, near the science buildings."},
    {name:"Frontier Hall (프런티어관)", nameKr:"프런티어관", cat:"dormitory", desc:"Graduate student dormitory.", walkTime:"6 min", lat:37.5853, lng:127.0268, kakao:"https://map.kakao.com/link/map/프런티어관,37.5853,127.0268"},
    {name:"Anam Global House", nameKr:"안암 글로벌하우스", cat:"dormitory", desc:"Off-campus dorm near Anam Station.", walkTime:"2 min", lat:37.5869, lng:127.0294, kakao:"https://map.kakao.com/link/map/안암글로벌하우스,37.5869,127.0294", directions:"From Anam Station Exit 1, walk about 100m. The Global House is right near the Back Gate area, very close to the station."},
    {name:"Horim Student House", nameKr:"호림학사", cat:"dormitory", desc:"Student dormitory.", walkTime:"6 min", lat:37.5853, lng:127.0273, kakao:"https://map.kakao.com/link/map/호림학사,37.5853,127.0273"},
    {name:"Crimson House", nameKr:"크림슨하우스", cat:"dormitory", desc:"Undergraduate dormitory on campus.", walkTime:"5 min", lat:37.5858, lng:127.0278, kakao:"https://map.kakao.com/link/map/크림슨하우스,37.5858,127.0278"},
    {name:"New Dormitory (신기숙사)", nameKr:"신기숙사", cat:"dormitory", desc:"Recently built dorm with modern facilities.", walkTime:"6 min", lat:37.5856, lng:127.0275, kakao:"https://map.kakao.com/link/map/신기숙사,37.5856,127.0275"},
    {name:"Faculty Apartments", nameKr:"교수아파트", cat:"dormitory", desc:"Residential area for professors.", walkTime:"5 min", lat:37.5860, lng:127.0265, kakao:"https://map.kakao.com/link/map/교수아파트,37.5860,127.0265"},
    {name:"Aegineung Dormitory", nameKr:"애기능기숙사", cat:"dormitory", desc:"Dorm near Aegineung area.", walkTime:"9 min", lat:37.5844, lng:127.0253, kakao:"https://map.kakao.com/link/map/애기능기숙사,37.5844,127.0253"},
    // ===== Research =====
    {name:"R&D Center", nameKr:"R&D센터", num:"319", cat:"research", desc:"Industry-university research center. Northwest campus.", walkTime:"8 min", lat:37.5905, lng:127.0267, kakao:"https://map.kakao.com/link/map/R&D센터,37.5905,127.0267"},
    {name:"Industry-Academy Hall", nameKr:"산학관", num:"241", cat:"research", desc:"Research and industry cooperation building. Southwest area.", walkTime:"10 min", lat:37.5842, lng:127.0245, kakao:"https://map.kakao.com/link/map/산학관,37.5842,127.0245"},
    {name:"HW Annex (하나과학관 별관)", nameKr:"하나과학관 별관", cat:"research", desc:"Science research annex.", walkTime:"8 min", lat:37.5857, lng:127.0255, kakao:"https://map.kakao.com/link/map/하나과학관별관,37.5857,127.0255"},
    {name:"KU-KIST", nameKr:"KU-KIST 융합대학원", cat:"research", desc:"Joint graduate school with Korea Inst. of Sci. & Tech.", walkTime:"10 min", lat:37.5843, lng:127.0250, kakao:"https://map.kakao.com/link/map/KU-KIST,37.5843,127.0250"},
    {name:"Bio-Tech Center", nameKr:"생명공학관", cat:"research", desc:"Biotechnology research facilities.", walkTime:"7 min", lat:37.5853, lng:127.0270, kakao:"https://map.kakao.com/link/map/생명공학관,37.5853,127.0270"},
    {name:"AI Center", nameKr:"인공지능관", cat:"research", desc:"AI and computing research center.", walkTime:"10 min", lat:37.5840, lng:127.0248, kakao:"https://map.kakao.com/link/map/인공지능관,37.5840,127.0248"},
    {name:"Future Convergence Hall", nameKr:"미래융합기술관", num:"249", cat:"research", desc:"Convergence technology research.", walkTime:"7 min", lat:37.5848, lng:127.0282, kakao:"https://map.kakao.com/link/map/미래융합기술관,37.5848,127.0282"},
    {name:"Alumni Hall", nameKr:"교우회관", cat:"research", desc:"Alumni association building.", walkTime:"10 min", lat:37.5920, lng:127.0357, kakao:"https://map.kakao.com/link/map/교우회관,37.5920,127.0357"},
    // ===== Facility =====
    {name:"Main Admin Bldg (본관)", nameKr:"본관", cat:"facility", desc:"University main admin building. Registrar, admin offices.", walkTime:"6 min", lat:37.5895, lng:127.0323, kakao:"https://map.kakao.com/link/map/본관,37.5895,127.0323"},
    {name:"Student Union", nameKr:"학생회관", cat:"facility", desc:"Student organizations and club rooms.", walkTime:"6 min", lat:37.5898, lng:127.0328, kakao:"https://map.kakao.com/link/map/학생회관,37.5898,127.0328"},
    {name:"International Office", nameKr:"국제교류처", cat:"facility", desc:"Office for international student support and exchange programs.", walkTime:"3 min", lat:37.5880, lng:127.0308, kakao:"https://map.kakao.com/link/map/국제교류처,37.5880,127.0308", directions:"From Anam Station Exit 2, walk toward the Main Gate. Enter through the gate, then immediately look left. The International Studies Hall (국제관) houses the International Office on the lower floors."},
    {name:"Career Center", nameKr:"취업지원센터", cat:"facility", desc:"Career guidance and job placement support.", walkTime:"7 min", lat:37.5899, lng:127.0320, kakao:"https://map.kakao.com/link/map/취업지원센터,37.5899,127.0320"},
    {name:"Post Office (우체국)", nameKr:"우체국", cat:"facility", desc:"Post office on campus for mail and parcels.", walkTime:"3 min", lat:37.5870, lng:127.0319, kakao:"https://map.kakao.com/link/map/우체국,37.5870,127.0319"},
    {name:"Bank (하나은행)", nameKr:"하나은행 고려대출장소", cat:"facility", desc:"Hana Bank branch on campus.", walkTime:"3 min", lat:37.5875, lng:127.0318, kakao:"https://map.kakao.com/link/map/하나은행,37.5875,127.0318"},
    {name:"ATM (KB/Hana)", nameKr:"ATM (KB/하나)", cat:"facility", desc:"ATMs available near Central Plaza.", walkTime:"7 min", lat:37.5897, lng:127.0321, kakao:"https://map.kakao.com/link/map/ATM,37.5897,127.0321"},
    {name:"Shuttle Bus Stop", nameKr:"셔틀버스 정류장", cat:"facility", desc:"Campus shuttle bus stop. Runs between campus areas.", walkTime:"4 min", lat:37.5880, lng:127.0338, kakao:"https://map.kakao.com/link/map/셔틀정류장,37.5880,127.0338"},
    {name:"Campus Police", nameKr:"캠퍼스 경비실", cat:"facility", desc:"Campus security office.", walkTime:"4 min", lat:37.5884, lng:127.0342, kakao:"https://map.kakao.com/link/map/경비실,37.5884,127.0342"},
    {name:"Parking Garage", nameKr:"주차장", cat:"facility", desc:"Underground parking near Central Plaza.", walkTime:"6 min", lat:37.5892, lng:127.0330, kakao:"https://map.kakao.com/link/map/주차장,37.5892,127.0330"},
    {name:"Back Gate (후문)", nameKr:"후문", cat:"facility", desc:"Back gate near Tiger Plaza. Convenient entrance from Anam Station Exit 1.", walkTime:"2 min", lat:37.5865, lng:127.0300, kakao:"https://map.kakao.com/link/map/후문,37.5865,127.0300", directions:"From Anam Station Exit 1, walk about 100m north. The Back Gate is right next to Tiger Plaza."},
    {name:"KU Chapel", nameKr:"고려대 채플", cat:"facility", desc:"University chapel for religious services.", walkTime:"6 min", lat:37.5893, lng:127.0305, kakao:"https://map.kakao.com/link/map/채플,37.5893,127.0305"},
    {name:"Anam Station (안암역)", nameKr:"안암역 (6호선)", cat:"facility", desc:"Subway Line 6 Anam Station. The closest station to campus. Exit 2 leads to the Main Gate, Exit 1 leads to the Back Gate and Tiger Plaza.", walkTime:"-", lat:37.5862, lng:127.0298, kakao:"https://map.kakao.com/link/map/안암역,37.5862,127.0298", directions:"Take Subway Line 6 (brown line) to Anam Station (안암역). Exit 2 for Main Gate (정문), Exit 1 for Back Gate (후문) and Tiger Plaza."},
    {name:"Hair Salon (미용실)", nameKr:"미용실", cat:"facility", desc:"Hair salon on campus.", walkTime:"3 min", lat:37.5871, lng:127.0324, kakao:"https://map.kakao.com/link/map/미용실,37.5871,127.0324"},
    {name:"Photo Studio (사진관)", nameKr:"사진관", cat:"facility", desc:"Photo studio for ID photos and portraits.", walkTime:"3 min", lat:37.5870, lng:127.0326, kakao:"https://map.kakao.com/link/map/사진관,37.5870,127.0326"},
    {name:"Travel Agency (여행사)", nameKr:"여행사", cat:"facility", desc:"Travel agency on campus for booking trips.", walkTime:"3 min", lat:37.5869, lng:127.0321, kakao:"https://map.kakao.com/link/map/여행사,37.5869,127.0321"},
    {name:"Laundry (세탁소)", nameKr:"세탁소", cat:"facility", desc:"Laundry service on campus.", walkTime:"3 min", lat:37.5871, lng:127.0318, kakao:"https://map.kakao.com/link/map/세탁소,37.5871,127.0318"},
    // ===== Cafe =====
    {name:"A Twosome Place (CJ법학관)", nameKr:"투썸플레이스", cat:"cafe", desc:"Popular Korean cafe chain inside CJ Law Hall. Coffee, tea, cakes, and pastries.", walkTime:"8 min", lat:37.5911, lng:127.0334, kakao:"https://map.kakao.com/link/map/투썸플레이스 CJ법학관,37.5911,127.0334"},
    {name:"Ari Cafe (미디어관)", nameKr:"아리카페 (미디어관)", cat:"cafe", desc:"Campus cafe inside the Media Hall. Quick coffee between classes.", walkTime:"5 min", lat:37.5892, lng:127.0312, kakao:"https://map.kakao.com/link/map/아리카페 미디어관,37.5892,127.0312"},
    {name:"Ari Cafe (R&D센터)", nameKr:"아리카페 (R&D센터)", cat:"cafe", desc:"Campus cafe inside the R&D Center.", walkTime:"8 min", lat:37.5905, lng:127.0267, kakao:"https://map.kakao.com/link/map/아리카페 R&D센터,37.5905,127.0267"},
    {name:"Ari Cafe (한국어교육관)", nameKr:"아리카페 (한국어교육관)", cat:"cafe", desc:"Campus cafe inside the Korean Language Education Hall.", walkTime:"6 min", lat:37.5895, lng:127.0341, kakao:"https://map.kakao.com/link/map/아리카페 한국어교육관,37.5895,127.0341"},
    {name:"Blue Port (현차관)", nameKr:"블루포트 (현차관)", cat:"cafe", desc:"Cafe in Hyundai Motor Business Hall.", walkTime:"9 min", lat:37.5908, lng:127.0353, kakao:"https://map.kakao.com/link/map/블루포트 현차관,37.5908,127.0353"},
    {name:"Blue Port (SK미래관)", nameKr:"블루포트 (SK미래관)", cat:"cafe", desc:"Cafe inside SK Future Hall. Great rest spot in the upper campus.", walkTime:"4 min", lat:37.5878, lng:127.0330, kakao:"https://map.kakao.com/link/map/블루포트 SK미래관,37.5878,127.0330"},
    {name:"The Bake (카페&베이커리)", nameKr:"더베이크", cat:"cafe", desc:"Cafe and bakery. Fresh bread and pastries with coffee.", walkTime:"5 min", lat:37.5888, lng:127.0318, kakao:"https://map.kakao.com/link/map/더베이크,37.5888,127.0318"},
    {name:"Deudieo Coffee (드디어커피)", nameKr:"드디어커피", cat:"cafe", desc:"Indie coffee shop on campus. Known for quality brews.", walkTime:"7 min", lat:37.5895, lng:127.0344, kakao:"https://map.kakao.com/link/map/드디어커피,37.5895,127.0344"},
    {name:"SingSing Juice (싱싱주스)", nameKr:"싱싱주스", cat:"cafe", desc:"Fresh juice and smoothie cafe.", walkTime:"3 min", lat:37.5868, lng:127.0321, kakao:"https://map.kakao.com/link/map/싱싱주스,37.5868,127.0321"},
    {name:"Pound Coffee (중앙광장)", nameKr:"파운드커피 (중앙광장)", cat:"cafe", desc:"Coffee shop at Central Plaza. Popular meeting spot.", walkTime:"7 min", lat:37.5898, lng:127.0322, kakao:"https://map.kakao.com/link/map/파운드커피 중앙광장,37.5898,127.0322"},
    {name:"Ediya Coffee (이디야커피)", nameKr:"이디야커피", cat:"cafe", desc:"Affordable Korean coffee chain. Budget-friendly drinks.", walkTime:"7 min", lat:37.5847, lng:127.0296, kakao:"https://map.kakao.com/link/map/이디야커피,37.5847,127.0296"},
    {name:"Pound Coffee (하나스퀘어)", nameKr:"파운드커피 (하나스퀘어)", cat:"cafe", desc:"Pound Coffee inside Hana Square.", walkTime:"3 min", lat:37.5876, lng:127.0320, kakao:"https://map.kakao.com/link/map/파운드커피 하나스퀘어,37.5876,127.0320"},
    {name:"CafeMoly", nameKr:"cafeMoly", cat:"cafe", desc:"Trendy campus cafe with creative drinks.", walkTime:"6 min", lat:37.5897, lng:127.0326, kakao:"https://map.kakao.com/link/map/cafeMoly,37.5897,127.0326"},
    {name:"Gong Cha (공차)", nameKr:"공차", cat:"cafe", desc:"Popular bubble tea chain. Milk tea, fruit tea, and smoothies.", walkTime:"5 min", lat:37.5854, lng:127.0295, kakao:"https://map.kakao.com/link/map/공차,37.5854,127.0295"},
    {name:"Coffee Square (커피스퀘어)", nameKr:"커피스퀘어", cat:"cafe", desc:"Campus coffee shop. Spacious seating area.", walkTime:"3 min", lat:37.5872, lng:127.0318, kakao:"https://map.kakao.com/link/map/커피스퀘어,37.5872,127.0318"},
    {name:"Coffee& (애기능생활관)", nameKr:"커피앤 (애기능생활관)", cat:"cafe", desc:"Coffee& cafe in Aegineung Living Hall area.", walkTime:"8 min", lat:37.5855, lng:127.0252, kakao:"https://map.kakao.com/link/map/커피앤,37.5855,127.0252"},
    {name:"Coffee& (카페)", nameKr:"커피앤", cat:"cafe", desc:"Coffee& campus cafe.", walkTime:"6 min", lat:37.5897, lng:127.0320, kakao:"https://map.kakao.com/link/map/커피앤,37.5897,127.0320"},
    {name:"ChaChaCoffeeCo (차차커피코)", nameKr:"차차커피코", cat:"cafe", desc:"Specialty coffee drinks.", walkTime:"3 min", lat:37.5869, lng:127.0326, kakao:"https://map.kakao.com/link/map/차차커피코,37.5869,127.0326"},
    {name:"Routine Coffee (루틴커피)", nameKr:"루틴커피", cat:"cafe", desc:"Specialty coffee shop on campus.", walkTime:"3 min", lat:37.5870, lng:127.0320, kakao:"https://map.kakao.com/link/map/루틴커피,37.5870,127.0320"},
    {name:"Club 1847 (카페)", nameKr:"클럽 1847", cat:"cafe", desc:"Named after KU founding year. Premium campus cafe.", walkTime:"5 min", lat:37.5889, lng:127.0318, kakao:"https://map.kakao.com/link/map/클럽1847,37.5889,127.0318"},
    // ===== Store =====
    {name:"CU (산학관)", nameKr:"CU (산학관)", cat:"store", desc:"CU convenience store in Industry-Academy Hall.", walkTime:"10 min", lat:37.5842, lng:127.0245, kakao:"https://map.kakao.com/link/map/CU 산학관,37.5842,127.0245"},
    {name:"GS25 (중앙광장)", nameKr:"GS25 (중앙광장)", cat:"store", desc:"GS25 convenience store at Central Plaza. Open late for study snacks.", walkTime:"7 min", lat:37.5898, lng:127.0321, kakao:"https://map.kakao.com/link/map/GS25 중앙광장,37.5898,127.0321"},
    {name:"Uni Store (하나스퀘어)", nameKr:"유니스토어 (하나스퀘어)", cat:"store", desc:"University store. School supplies, snacks, and essentials.", walkTime:"3 min", lat:37.5876, lng:127.0318, kakao:"https://map.kakao.com/link/map/유니스토어 하나스퀘어,37.5876,127.0318"},
    {name:"Uni Store (중앙광장)", nameKr:"유니스토어 (중앙광장)", cat:"store", desc:"University store at Central Plaza.", walkTime:"7 min", lat:37.5898, lng:127.0320, kakao:"https://map.kakao.com/link/map/유니스토어 중앙광장,37.5898,127.0320"},
    {name:"E-Mart 24 (하나스퀘어)", nameKr:"이마트24 (하나스퀘어)", cat:"store", desc:"E-Mart 24 convenience store in Hana Square.", walkTime:"3 min", lat:37.5876, lng:127.0319, kakao:"https://map.kakao.com/link/map/이마트24 하나스퀘어,37.5876,127.0319"},
    {name:"E-Mart 24 (현차관)", nameKr:"이마트24 (현차관)", cat:"store", desc:"E-Mart 24 inside Hyundai Motor Business Hall.", walkTime:"9 min", lat:37.5908, lng:127.0353, kakao:"https://map.kakao.com/link/map/이마트24 현차관,37.5908,127.0353"},
    {name:"E-Mart 24 (타이거플라자)", nameKr:"이마트24 (타이거프라자)", cat:"store", desc:"E-Mart 24 at Tiger Plaza.", walkTime:"2 min", lat:37.5867, lng:127.0303, kakao:"https://map.kakao.com/link/map/이마트24 타이거플라자,37.5867,127.0303"},
    {name:"E-Mart 24 (중앙도서관)", nameKr:"이마트24 (중앙도서관)", cat:"store", desc:"E-Mart 24 in the Central Library area.", walkTime:"8 min", lat:37.5903, lng:127.0335, kakao:"https://map.kakao.com/link/map/이마트24 중앙도서관,37.5903,127.0335"},
    {name:"E-Mart 24 (교육관)", nameKr:"이마트24 (교육관)", cat:"store", desc:"E-Mart 24 in the Education Hall area.", walkTime:"10 min", lat:37.5915, lng:127.0348, kakao:"https://map.kakao.com/link/map/이마트24 교육관,37.5915,127.0348"},
    {name:"7-Eleven (세븐일레븐)", nameKr:"세븐일레븐", cat:"store", desc:"7-Eleven convenience store on campus.", walkTime:"3 min", lat:37.5871, lng:127.0322, kakao:"https://map.kakao.com/link/map/세븐일레븐,37.5871,127.0322"},
    {name:"Ddorang (또랑/매점)", nameKr:"또랑", cat:"store", desc:"Small campus shop for snacks and daily necessities.", walkTime:"7 min", lat:37.5897, lng:127.0322, kakao:"https://map.kakao.com/link/map/또랑,37.5897,127.0322"},
    {name:"Crimson Store (기념품)", nameKr:"크림슨 스토어", cat:"store", desc:"Official KU merchandise store. Crimson gear, hoodies, and souvenirs!", walkTime:"7 min", lat:37.5896, lng:127.0320, kakao:"https://map.kakao.com/link/map/크림슨스토어,37.5896,127.0320"},
    {name:"Morning Glory (문구점)", nameKr:"모닝글로리", cat:"store", desc:"Stationery store. Notebooks, pens, and school supplies.", walkTime:"3 min", lat:37.5870, lng:127.0321, kakao:"https://map.kakao.com/link/map/모닝글로리,37.5870,127.0321"},
    {name:"Copy Center (과학도서관)", nameKr:"복사부 (과학도서관)", cat:"store", desc:"Print and copy service at the Science Library.", walkTime:"8 min", lat:37.5846, lng:127.0266, kakao:"https://map.kakao.com/link/map/복사부,37.5846,127.0266"},
    {name:"Copy Center (중앙도서관)", nameKr:"복사부 (중앙도서관)", cat:"store", desc:"Print and copy service at the Central Library.", walkTime:"8 min", lat:37.5903, lng:127.0335, kakao:"https://map.kakao.com/link/map/복사부 중앙도서관,37.5903,127.0335"},
    {name:"FutureINet (퓨처아이넷)", nameKr:"퓨처아이넷", cat:"store", desc:"IT service and printing shop on campus.", walkTime:"3 min", lat:37.5869, lng:127.0320, kakao:"https://map.kakao.com/link/map/퓨처아이넷,37.5869,127.0320"},
    {name:"KU Optician (안경원)", nameKr:"고려대학교 안경콘택트", cat:"store", desc:"Optical shop on campus. Glasses and contact lenses.", walkTime:"3 min", lat:37.5868, lng:127.0318, kakao:"https://map.kakao.com/link/map/안경원,37.5868,127.0318"},
    {name:"Tiger Optician (타이거안경원)", nameKr:"타이거안경원", cat:"store", desc:"Another optical shop on campus.", walkTime:"2 min", lat:37.5867, lng:127.0303, kakao:"https://map.kakao.com/link/map/타이거안경원,37.5867,127.0303"}
];

// Dynamically compute realistic walk times from Anam Station
(function() {
    function haversineDist(lat1, lng1, lat2, lng2) {
        var R = 6371000;
        var dLat = (lat2-lat1)*Math.PI/180, dLng = (lng2-lng1)*Math.PI/180;
        var a = Math.sin(dLat/2)*Math.sin(dLat/2) + Math.cos(lat1*Math.PI/180)*Math.cos(lat2*Math.PI/180)*Math.sin(dLng/2)*Math.sin(dLng/2);
        return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1-a));
    }
    KU_BUILDINGS.forEach(function(b) {
        if (b.walkTime === '-') return;
        var dist = haversineDist(ANAM_STN.lat, ANAM_STN.lng, b.lat, b.lng);
        var walkDist = dist * 1.35;
        var mins = Math.round(walkDist / 80);
        if (mins < 1) mins = 1;
        b.walkTime = mins + ' min from Anam Stn.';
    });
})();
