// negotiated-congestion grid router. layers: 0=F 1=B. planes via vias.
#include <bits/stdc++.h>
using namespace std; typedef pair<double,double> P;
// the defaults are the wearable's board; ../../programmer/make_board.py sets others with -D
#ifndef BX0
#define BX0 0
#define BX1 27
#define BY1 32.7
#define NOTCH 1
#define TRACK .127
#define VIA .4
#define DRILL .2
#define CLEAR .106
#endif
const double G=.05; const int NX=BX1/G+1.5,NY=BY1/G+1.5; const double HW=TRACK/2.,VR=VIA/2.,CL=CLEAR,HR=DRILL/2.;
struct Poly{int net; int lay; int kind; vector<P> p;}; // lay bit0 F bit1 B ; kind 0 pad 1 copper(track/via) 2 hole
static double segd(double x,double y,P a,P b){double dx=b.first-a.first,dy=b.second-a.second,l=dx*dx+dy*dy,t=l?((x-a.first)*dx+(y-a.second)*dy)/l:0;t=max(0.,min(1.,t));return hypot(x-a.first-t*dx,y-a.second-t*dy);}
static bool in(double x,double y,const vector<P>&p){bool c=0;for(size_t i=0,j=p.size()-1;i<p.size();j=i++)if((p[i].second>y)!=(p[j].second>y)&&x<(p[j].first-p[i].first)*(y-p[i].second)/(p[j].second-p[i].second)+p[i].first)c=!c;return c;}
static double dist(double x,double y,const vector<P>&p){if(in(x,y,p))return 0;double d=1e9;for(size_t i=0,j=p.size()-1;i<p.size();j=i++)d=min(d,segd(x,y,p[i],p[j]));return d;}
#define ID(x,y) ((y)*NX+(x))
const int N=NX*NY; static int ownT[2][N],ownV[N]; // 0 free, net>0, -1 blocked
static int occT[2][N],occV[N]; static float hisT[2][N],hisV[N];
static double depth(double x,double y,const vector<P>&p){if(!in(x,y,p))return -1;double d=1e9;for(size_t i=0,j=p.size()-1;i<p.size();j=i++)d=min(d,segd(x,y,p[i],p[j]));return d;}
static int occS[2][N]; static bool softT[2][N]; const double SOFT=.2; // wished spacing
static void put(int&o,int n){ if(o==0)o=n; else if(o!=n)o=-1; }
struct Net{int id; bool plane; string name; vector<vector<int>> pads; /* node lists: l*N+cell */ vector<vector<int>> paths; vector<int> sT[2],sV,sS[2];};
int main(int c,char**v){ ifstream f(v[1]); string w; vector<Poly> P_; map<int,Net> nets; vector<array<double,4>> edges,keepT,keepV,keepF; 
 while(f>>w){ if(w=="net"){Net n;f>>n.id>>n.plane>>n.name;nets[n.id]=n;} else if(w=="poly"){Poly q;int k;f>>q.net>>q.lay>>q.kind>>k;q.p.resize(k);for(auto&a:q.p)f>>a.first>>a.second;P_.push_back(q);} else if(w=="edge"){array<double,4>e;for(auto&a:e)f>>a;edges.push_back(e);} else if(w=="keep"){array<double,4>e;int t;f>>t;for(auto&a:e)f>>a;(t==2?keepF:t?keepT:keepV).push_back(e);if(t==1)keepV.push_back(e);} }
 const double SX0=8.4,SX1=18.6,SY0=-1,SY1=2.3;
 for(int y=0;y<NY;y++)for(int x=0;x<NX;x++){double X=x*G,Y=y*G;double d=min({X-BX0,BX1-X,Y,BY1-Y});for(auto&e:edges)d=min(d,segd(X,Y,{e[0],e[1]},{e[2],e[3]}));if(NOTCH&&X>SX0&&X<SX1&&Y>SY0&&Y<SY1)d=-1; int i=ID(x,y);
  if(d<.25+HW+.01)ownT[0][i]=ownT[1][i]=-1; if(d<.25+VR+.01)ownV[i]=-1;
  for(auto&k:keepF)if(X>k[0]&&X<k[2]&&Y>k[1]&&Y<k[3])ownT[0][i]=-1; for(auto&k:keepT)if(X>k[0]-HW&&X<k[2]+HW&&Y>k[1]-HW&&Y<k[3]+HW)ownT[0][i]=ownT[1][i]=-1; for(auto&k:keepV)if(X>k[0]-VR&&X<k[2]+VR&&Y>k[1]-VR&&Y<k[3]+VR)ownV[i]=-1;}
 for(auto&q:P_){double x0=1e9,x1=-1e9,y0=1e9,y1=-1e9;for(auto&a:q.p){x0=min(x0,a.first);x1=max(x1,a.first);y0=min(y0,a.second);y1=max(y1,a.second);} vector<int> cells; vector<double> dep; double m=.65;
  for(int y=max(0,(int)((y0-m)/G));y<=min(NY-1,(int)((y1+m)/G+1));y++)for(int x=max(0,(int)((x0-m)/G));x<=min(NX-1,(int)((x1+m)/G+1));x++){double d=dist(x*G,y*G,q.p);int i=ID(x,y);
   if(q.kind==2){ if(d<HW+.2)for(int l=0;l<2;l++)ownT[l][i]=q.net&&d>=HW+.2?ownT[l][i]:(put(ownT[l][i],q.net?q.net:-1),ownT[l][i]); if(d<HR+.25+.005)ownV[i]=-1; continue; }
   for(int l=0;l<2;l++)if(q.lay>>l&1){ if(d>0&&d<HW+SOFT&&q.kind!=2)softT[l][i]=1; if(d<HW+CL)put(ownT[l][i],q.net?q.net:-1); }
   if(d<VR+CL)put(ownV[i],q.net?q.net:-1); 
   if(q.kind==0&&d<VR*.6)ownV[i]=-1; // no via in pad
   if(d==0&&q.kind==0)for(int l=0;l<2;l++)if(q.lay>>l&1){cells.push_back(l*N+i);dep.push_back(depth(x*G,y*G,q.p));}}
  if(!dep.empty()){double md=min(.25,.8**max_element(dep.begin(),dep.end()));vector<int> c2;for(size_t k=0;k<cells.size();k++)if(dep[k]>=md)c2.push_back(cells[k]);cells=c2;}
  if(q.kind==0&&q.net&&nets.count(q.net))nets[q.net].pads.push_back(cells);}
 auto disc=[&](double r){vector<int> o;int k=r/G+1;for(int y=-k;y<=k;y++)for(int x=-k;x<=k;x++)if(hypot(x,y)*G<r-1e-9)o.push_back((y+500)*2000+x+500);return o;};
 auto dTT=disc(2*HW+CL),dTV=disc(HW+VR+CL),dVV=disc(max(2*VR+CL,2*HR+.255)),dS=disc(2*HW+SOFT);
 static int mk[5][N];int stamp=0;
 auto addst=[&](Net&n,int sg){for(int l=0;l<2;l++)for(int i:n.sT[l])occT[l][i]+=sg;for(int l=0;l<2;l++)for(int i:n.sS[l])occS[l][i]+=sg;for(int i:n.sV)occV[i]+=sg;};
 auto mkst=[&](Net&n){stamp++;for(auto&s:n.sT)s.clear();for(auto&s:n.sS)s.clear();n.sV.clear();auto sp=[&](int i,const vector<int>&d,int which){int X=i%NX,Y=i/NX;for(int q:d){int x=X+q%2000-500,y=Y+q/2000-500;if(x<0||y<0||x>=NX||y>=NY)continue;int j=ID(x,y);if(mk[which][j]==stamp)continue;mk[which][j]=stamp;(which<2?n.sT[which]:which==2?n.sV:n.sS[which-3]).push_back(j);}};
  for(auto&p:n.paths)for(size_t k=0;k<p.size();k++){int l=p[k]/N,i=p[k]%N;if(l<2){sp(i,dTT,l);sp(i,dS,3+l);sp(i,dTV,2);} bool via=(l==2)||(k&&p[k-1]%N==i&&p[k-1]/N!=l);if(via){sp(i,dTV,0);sp(i,dTV,1);sp(i,dVV,2);}}};
 static float g[3*N];static int from[3*N],vis[3*N];int vs=0; static char tgt[3*N];
 auto route=[&](Net&n,double pres)->bool{ n.paths.clear(); int m=n.pads.size(); if(m==0)return true; bool ok=true;
  vector<char> done(m,0); vector<int> tree; auto run=[&](vector<int> src,vector<int> targets,bool plane)->int{ vs++; typedef pair<float,int> Q; priority_queue<Q,vector<Q>,greater<Q>> pq; for(int t:targets)tgt[t]=1; if(plane)tgt[2*N]=0; int end=-1;
   for(int s:src)if(vis[s]!=vs){vis[s]=vs;g[s]=0;from[s]=-1;pq.push({0,s});}
   while(!pq.empty()){auto[d,u]=pq.top();pq.pop();if(d>g[u]+1e-6)continue;int l=u/N,i=u%N;if((l<2&&tgt[u])||(plane&&l==2)){end=u;break;}int X=i%NX,Y=i/NX;
    auto rel=[&](int w,double cst){float nd=d+cst;if(vis[w]!=vs||nd<g[w]-1e-6){vis[w]=vs;g[w]=nd;from[w]=u;pq.push({nd,w});}};
    for(int a=-1;a<=1;a++)for(int b=-1;b<=1;b++)if(a||b){int x=X+a,y=Y+b;if(x<0||y<0||x>=NX||y>=NY)continue;int j=ID(x,y);if(ownT[l][j]&&ownT[l][j]!=n.id)continue;double len=(a&&b)?1.414:1;rel(l*N+j,len*(1+hisT[l][j])*(1+pres*occT[l][j]));}
    if(ownV[i]==0||ownV[i]==n.id){ int ol=1-l; double vc=(plane?6:18)*(1+hisV[i])*(1+pres*occV[i]); if(ownT[ol][i]==0||ownT[ol][i]==n.id){ if(plane)rel(2*N+i,vc); else rel(ol*N+i,vc);} }
   } for(int t:targets)tgt[t]=0; return end;};
  auto back=[&](int e){vector<int> p;for(int u=e;u>=0;u=from[u])p.push_back(u);reverse(p.begin(),p.end());return p;};
  if(n.plane){ for(int k=0;k<m;k++){ if(n.pads[k].empty())continue; vector<int> t=tree; int e=run(n.pads[k],t,true); if(e<0){ok=false;continue;} auto p=back(e); n.paths.push_back(p); for(int u:p)if(u/N<2)tree.push_back(u);} return ok;}
  tree=n.pads[0];done[0]=1; for(int it=1;it<m;it++){vector<int> t;for(int k=0;k<m;k++)if(!done[k])t.insert(t.end(),n.pads[k].begin(),n.pads[k].end());int e=run(tree,t,false);if(e<0)return false;auto p=back(e);n.paths.push_back(p);tree.insert(tree.end(),p.begin(),p.end());for(int k=0;k<m;k++)if(!done[k]&&find(n.pads[k].begin(),n.pads[k].end(),e)!=n.pads[k].end()){done[k]=1;tree.insert(tree.end(),n.pads[k].begin(),n.pads[k].end());}} return ok;};
 // polishing: one net at a time, the others fixed; state = cell and direction of arrival
 const int M=3*N; static float gd[9*M]; static int fd[9*M],vd[9*M]; int vv=0; const int DX[8]={1,1,0,-1,-1,-1,0,1},DY[8]={0,1,1,1,0,-1,-1,-1}; const float TURN[5]={0,3,14,60,1000};
 auto polish=[&](Net&n)->bool{ int m=n.pads.size(); vector<vector<int>> out; vector<char> done(m,0); vector<int> tree;
  auto freeT=[&](int l,int j){return (ownT[l][j]==0||ownT[l][j]==n.id)&&occT[l][j]==0;}; vector<int> own; auto freeV=[&](int i){if((ownV[i]&&ownV[i]!=n.id)||occV[i])return false;for(int q:own){double h=hypot(i%NX-q%NX,i/NX-q/NX)*G;if(h>0&&h<2*VR+.06)return false;}return true;};
  auto run=[&](const vector<int>&src,const vector<int>&targets,bool plane){ vv++; typedef pair<float,int> Q; priority_queue<Q,vector<Q>,greater<Q>> pq; int bx0=NX,bx1=0,by0=NY,by1=0; for(int t:targets){tgt[t]=1;int q=t%N;bx0=min(bx0,q%NX);bx1=max(bx1,q%NX);by0=min(by0,q/NX);by1=max(by1,q/NX);} int end=-1;
   auto H=[&](int i)->float{if(plane)return 0;int X=i%NX,Y=i/NX,a=max({bx0-X,0,X-bx1}),b=max({by0-Y,0,Y-by1});return max(a,b)+.4142f*min(a,b);};
   for(int s:src){int u=8*M+s;if(vd[u]!=vv){vd[u]=vv;gd[u]=0;fd[u]=-1;pq.push({H(s%N),u});}}
   while(!pq.empty()){auto[f0,u]=pq.top();pq.pop();int dir=u/M,c=u%M,l=c/N,i=c%N;float d=gd[u];if(f0>d+H(i)+1e-3)continue;if((l<2&&tgt[c])||(plane&&l==2)){end=u;break;}int X=i%NX,Y=i/NX;
    auto rel=[&](int w,double cst){float nd=d+cst;if(vd[w]!=vv||nd<gd[w]-1e-5){vd[w]=vv;gd[w]=nd;fd[w]=u;pq.push({nd+H(w%M%N),w});}};
    for(int a=0;a<8;a++){int x=X+DX[a],y=Y+DY[a];if(x<0||y<0||x>=NX||y>=NY)continue;int j=ID(x,y);if(!freeT(l,j))continue;int df=dir==8?0:abs(dir-a);if(df>4)df=8-df;rel(a*M+l*N+j,(a&1?1.4142:1)*((occS[l][j]>0||softT[l][j])?1.25:1)+TURN[df]);}
    if(freeV(i)){int ol=1-l;if(plane)rel(8*M+2*N+i,8);else if(freeT(ol,i))rel(8*M+ol*N+i,30);}
   } for(int t:targets)tgt[t]=0; vector<int> p; for(int u=end;u>=0;u=fd[u])p.push_back(u%M); reverse(p.begin(),p.end()); return p;};
  if(n.plane){for(int k=0;k<m;k++){if(n.pads[k].empty())continue;auto p=run(n.pads[k],tree,true);if(p.empty())return false;out.push_back(p);if(p.back()/N==2)own.push_back(p.back()%N);for(int u:p)if(u/N<2)tree.push_back(u);}}
  else {tree=n.pads[0];done[0]=1;for(int it=1;it<m;it++){vector<int> t;for(int k=0;k<m;k++)if(!done[k])t.insert(t.end(),n.pads[k].begin(),n.pads[k].end());auto p=run(tree,t,false);if(p.empty())return false;out.push_back(p);tree.insert(tree.end(),p.begin(),p.end());for(int k=0;k<m;k++)if(!done[k]&&find(n.pads[k].begin(),n.pads[k].end(),p.back())!=n.pads[k].end()){done[k]=1;tree.insert(tree.end(),n.pads[k].begin(),n.pads[k].end());}}}
  n.paths=out; return true;};
 vector<int> ord;for(auto&[i,n]:nets)ord.push_back(i); if(c>3){mt19937 rg(atoi(v[3]));shuffle(ord.begin(),ord.end(),rg);} double pres=.5;int it;int conf=1; set<string> fail; auto T0=chrono::steady_clock::now();
 for(it=0;it<400;it++){fail.clear();for(int id:ord){Net&n=nets[id];
   if(it){bool bad=n.paths.empty();for(auto&p:n.paths)for(size_t k=0;k<p.size()&&!bad;k++){int l=p[k]/N,i=p[k]%N;if(l<2&&occT[l][i]>1)bad=1;bool via=l==2||(k&&p[k-1]%N==i);if(via&&occV[i]>1)bad=1;}if(!bad)continue;}
   addst(n,-1);if(!route(n,pres))fail.insert(n.name);mkst(n);addst(n,1);}
  conf=0;for(auto&[id,n]:nets){bool bad=0;for(auto&p:n.paths)for(size_t k=0;k<p.size();k++){int l=p[k]/N,i=p[k]%N;if(l<2&&occT[l][i]>1){hisT[l][i]+=.4;bad=1;}bool via=l==2||(k&&p[k-1]%N==i);if(via&&occV[i]>1){hisV[i]+=1;bad=1;}}conf+=bad;}
  if(it%10==0||!conf){fprintf(stderr,"it %d conflicts %d fail",it,conf);for(auto&s:fail)fprintf(stderr," %s",s.c_str());fprintf(stderr,"\n");} if(!conf)break; pres=min(pres*1.25,60.);rotate(ord.begin(),ord.begin()+1,ord.end()); if(chrono::duration<double>(chrono::steady_clock::now()-T0).count()>75)break;}
 if(!conf&&fail.empty()){double best=1e9;for(int round=0;round<5;round++){int bad=0;for(int id:ord){Net&n=nets[id];addst(n,-1);if(!polish(n))bad++;mkst(n);addst(n,1);} double len=0;int via=0,turn=0;for(auto&[id,n]:nets)for(auto&p:n.paths){int pd=0;for(size_t k=1;k<p.size();k++){int dd=p[k]%N-p[k-1]%N;if(!dd||p[k]/N==2){via++;pd=0;continue;}len+=(abs(dd)==1||abs(dd)==NX)?G:G*1.4142;if(pd&&dd!=pd)turn++;pd=dd;}} fprintf(stderr,"polish %d kept %d length %.1f vias %d corners %d\n",round,bad,len,via,turn);rotate(ord.begin(),ord.begin()+ord.size()/3,ord.end()); double score=len+1.5*via+.15*turn; if(score>best-.5)break; best=score;}}
 ofstream o(v[2]);for(auto&[id,n]:nets)for(auto&p:n.paths){o<<n.name;for(int u:p)o<<" "<<u/N<<","<<(u%N)%NX*G<<","<<(u%N)/NX*G;o<<"\n";} fprintf(stderr,"end it %d conflicts %d fails %zu\n",it,conf,fail.size()); return conf||fail.size();}
