#include <bits/stdc++.h>
using namespace std;typedef uint32_t u;
int M[43][43];
// state r,c,dir2,R5,D7,T23,S11
inline size_t id(int r,int c,int d,int R,int D,int T,int s){return ((((((size_t)r*43+c)*2+d)*5+R)*7+D)*23+T)*11+s;}
int main(int a,char**v){ifstream f(v[1]);for(auto&r:M)for(int&x:r)f>>x;
 size_t N=(size_t)43*43*2*5*7*23*11;const uint64_t INF=~0ull;vector<uint64_t>C(N,INF);vector<int8_t>B(N,-1);vector<uint8_t>ways(N,0);
 // prev code: prevdir(0,1,2=start)*2+ladder ; prev T,R,D,S derivable
 auto relax=[&](size_t j,uint64_t c,int b,int w){if(c<C[j]){C[j]=c;B[j]=b;ways[j]=w;}else if(c==C[j])ways[j]=min(3,ways[j]+w);};
 auto cost=[&](int r,int c,int l){uint64_t p=M[r][c]%16+4*l,s=((131*r+197*c+53*M[r][c])^((r+1)*(c+1)))%997;return p<<32|s;};
 auto st=[&](int r,int c){return (((r+1)*(c+1))^M[r][c])%11;};
 for(int r=0;r<43;r++)for(int c=0;c<43;c++)for(int d=0;d<2;d++)for(int l=0;l<2;l++){
  int k=l?3:1;if(l&&!(M[r][c]>>(4+d)&1))continue;int nr=r+(d?k:0),nc=c+(d?0:k);if(nr>42||nc>42)continue;
  uint64_t w=cost(nr,nc,l);int q=st(nr,nc);int dR=l&&!d,dD=l&&d;
  if(!r&&!c){relax(id(nr,nc,d,dR,dD,0,q),w,4+l,1);continue;}
  for(int pd=0;pd<2;pd++)for(int R=0;R+dR<5;R++)for(int D=0;D+dD<7;D++)for(int T=0;T+(pd!=d)<23;T++)for(int s=0;s<11;s++){
   size_t i=id(r,c,pd,R,D,T,s);if(C[i]==INF)continue;relax(id(nr,nc,d,R+dR,D+dD,T+(pd!=d),(s+q)%11),C[i]+w,pd*2+l,ways[i]);}}
 int d=C[id(42,42,0,4,6,22,5)]<=C[id(42,42,1,4,6,22,5)]?0:1;
 for(int e=0;e<2;e++){size_t i=id(42,42,e,4,6,22,5);cerr<<"cost "<<(C[i]>>32)<<" "<<(u)C[i]<<" ways "<<(int)ways[i]<<"\n";}
 int r=42,c=42,R=4,D=6,T=22,s=5;vector<array<int,3>>P;
 while(r||c){int b=B[id(r,c,d,R,D,T,s)],l=b&1,pd=b>>1;P.push_back({r,c,l});s=(s-st(r,c)+11)%11;int k=l?3:1;if(d)r-=k,D-=l;else c-=k,R-=l;if(pd<2){T-=pd!=d;d=pd;}}
 P.push_back({0,0,0});reverse(P.begin(),P.end());cout<<"[";for(size_t i=0;i<P.size();i++)cout<<(i?",":"")<<"["<<P[i][0]<<","<<P[i][1]<<","<<P[i][2]<<"]";cout<<"]";}
