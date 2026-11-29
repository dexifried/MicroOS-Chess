#pragma once
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <vector>
#include <algorithm>
namespace chesslocal {
enum {P=1,N,B,R,Q,K};
struct Move {int8_t f,t,p,flag;};
struct Pos {int8_t b[128]; int8_t turn; uint8_t castle; int8_t ep; uint16_t half;};
inline bool on(int i){return i>=0&&i<128&&!(i&0x88);}
inline int sign(int x){return (x>0)-(x<0);}
inline Pos start(){Pos p{}; int a[]={R,N,B,Q,K,B,N,R};for(int i=0;i<8;i++){p.b[i]=-a[i];p.b[i+16]=-P;p.b[96+i]=P;p.b[112+i]=a[i];}p.turn=1;p.castle=15;p.ep=-1;return p;}
static const int kn[]={-33,-31,-18,-14,14,18,31,33};
static const int ray[]={-17,-16,-15,-1,1,15,16,17};
inline bool attack(const Pos& p,int target,int by){
 for(int i=0;i<128;i++){if(!on(i)||sign(p.b[i])!=by)continue;int a=abs(p.b[i]);
 if(a==P){if(target==i-16*by-1||target==i-16*by+1)return true;continue;}
 if(a==N){for(int d:kn)if(i+d==target&&on(i+d))return true;continue;}
 for(int d:ray){bool diag=abs(d)==15||abs(d)==17;if((a==B&&!diag)||(a==R&&diag))continue;
 for(int t=i+d;on(t);t+=d){if(t==target)return true;if(p.b[t]||a==K)break;}}
 }return false;}
inline bool check(const Pos&p,int side){for(int i=0;i<128;i++)if(on(i)&&p.b[i]==side*K)return attack(p,i,-side);return true;}
inline int rookbit(int i){return i==119?1:i==112?2:i==7?4:i==0?8:0;}
inline Pos apply(Pos p,Move m){int piece=p.b[m.f],cap=p.b[m.t],s=p.turn;p.b[m.f]=0;p.b[m.t]=m.p?m.p*s:piece;
 if(m.flag==1)p.b[m.t+16*s]=0;
 if(m.flag==2){int f=m.t>m.f?m.f+3:m.f-4,t=m.t>m.f?m.f+1:m.f-1;p.b[t]=p.b[f];p.b[f]=0;}
 if(abs(piece)==K)p.castle&=s==1?~3:~12;
 if(abs(piece)==R)p.castle&=~rookbit(m.f);if(abs(cap)==R)p.castle&=~rookbit(m.t);
 p.ep=abs(piece)==P&&abs(m.t-m.f)==32?(m.t+m.f)/2:-1;
 p.half=abs(piece)==P||cap||m.flag==1?0:p.half+1;p.turn=-s;return p;}
inline std::vector<Move> legal(const Pos&p){std::vector<Move> out;out.reserve(48);int s=p.turn;
 for(int i=0;i<128;i++){if(!on(i)||sign(p.b[i])!=s)continue;int a=abs(p.b[i]);
 auto add=[&](int t,int flag=0){if(!on(t)||sign(p.b[t])==s||abs(p.b[t])==K)return;
 if(a==P&&(t<8||t>=112)){for(int pr:{Q,R,B,N}){Move m{(int8_t)i,(int8_t)t,(int8_t)pr,(int8_t)flag};if(!check(apply(p,m),s))out.push_back(m);}}
 else {Move m{(int8_t)i,(int8_t)t,0,(int8_t)flag};if(!check(apply(p,m),s))out.push_back(m);}};
 if(a==P){int t=i-16*s;if(on(t)&&!p.b[t]){add(t);int u=t-16*s;if((i>>4)==(s==1?6:1)&&!p.b[u])add(u);}
 for(int d:{-1,1}){int u=t+d;if(!on(u))continue;if(sign(p.b[u])==-s)add(u);else if(u==p.ep&&!p.b[u]&&p.b[u+16*s]==-s*P)add(u,1);}continue;}
 if(a==N){for(int d:kn)add(i+d);continue;}
 for(int d:ray){bool diag=abs(d)==15||abs(d)==17;if((a==B&&!diag)||(a==R&&diag))continue;for(int t=i+d;on(t);t+=d){add(t);if(p.b[t]||a==K)break;}}
 int h=s==1?116:4, bits=s==1?1:4;
 if(a==K&&i==h&&!check(p,s)){
 if((p.castle&bits)&&p.b[i+3]==s*R&&!p.b[i+1]&&!p.b[i+2]&&!attack(p,i+1,-s)&&!attack(p,i+2,-s))add(i+2,2);
 if((p.castle&(bits<<1))&&p.b[i-4]==s*R&&!p.b[i-1]&&!p.b[i-2]&&!p.b[i-3]&&!attack(p,i-1,-s)&&!attack(p,i-2,-s))add(i-2,2);
 }}
 return out;}
inline bool dead(const Pos&p){int minor=0,bishopColor=-1;bool onlyB=true;for(int i=0;i<128;i++){if(!on(i))continue;int a=abs(p.b[i]);if(a==0||a==K)continue;if(a!=B&&a!=N)return false;minor++;if(a==N)onlyB=false;else {int c=((i>>4)+(i&7))&1;if(bishopColor<0)bishopColor=c;else if(bishopColor!=c)onlyB=false;}}return minor<=1||onlyB;}
inline int eval(const Pos&p){static int value[]={0,100,320,330,500,900,0};int z=0;for(int i=0;i<128;i++){if(!on(i)||!p.b[i])continue;int a=abs(p.b[i]),s=sign(p.b[i]);int r=i>>4,f=i&7;int center=14-abs(2*r-7)-abs(2*f-7);z+=s*(value[a]+((a==N||a==B)?center*3:a==P?center:0));}return z*p.turn;}
inline int search(const Pos&p,int depth,int alpha,int beta){if(depth<=0)return eval(p);auto v=legal(p);if(v.empty())return check(p,p.turn)?-29000-depth:0; if(dead(p)||p.half>=150)return 0;
 for(auto m:v){int sc=-search(apply(p,m),depth-1,-beta,-alpha);if(sc>=beta)return sc;if(sc>alpha)alpha=sc;}return alpha;}
inline Move best(const Pos&p,int level){auto v=legal(p);if(v.empty())return {-1,-1,0,0};int best=-32000;Move choice=v[0];for(auto m:v){
#ifdef ARDUINO
 delay(1);
#endif
 int score=-search(apply(p,m),level>=2?2:1,-32000,32000);if(level==0)score+=(rand()%181)-90;else if(level==1)score+=(rand()%61)-30;if(score>best){best=score;choice=m;}}return choice;}
}
