#include <cstdio>
#include <climits>
int n;int D[12][12],P[12][12],I[12][12],a[12],b[12];long best=LONG_MAX;int cnt=0;
void r(int i,int used,long c){if(c>best)return;if(i==n){if(c<best){best=c;cnt=0;for(int k=0;k<n;k++)b[k]=a[k];}cnt++;return;}
 for(int s=0;s<n;s++)if(!(used>>s&1)&&P[i][s]>=0){long d=c+P[i][s];for(int k=0;k<i;k++)d+=I[i][k]*D[s][a[k]];a[i]=s;r(i+1,used|1<<s,d);}}
int main(){scanf("%d",&n);int(*Ms[3])[12]={D,P,I};for(auto M:Ms)for(int i=0;i<n;i++)for(int j=0;j<n;j++)scanf("%d",&M[i][j]);r(0,0,0);for(int k=0;k<n;k++)printf(k?",%d":"%d",b[k]);printf("|%ld %d\n",best,cnt);}
