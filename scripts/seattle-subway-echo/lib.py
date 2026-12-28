# modular Gaussian elimination helpers
def solve_mod(A,b,p):
    n=len(A[0]);M=[list(r)+[v] for r,v in zip(A,b)];row=0
    for c in range(n):
        r=next((r for r in range(row,len(M)) if M[r][c]%p),None)
        if r is None: return None
        M[row],M[r]=M[r],M[row];iv=pow(M[row][c],-1,p);M[row]=[x*iv%p for x in M[row]]
        for r2 in range(len(M)):
            if r2!=row and M[r2][c]: f=M[r2][c];M[r2]=[(x-f*y)%p for x,y in zip(M[r2],M[row])]
        row+=1
    return [M[i][n] for i in range(n)]
def matinv(A,p):
    n=len(A);cols=[solve_mod(A,[int(i==j) for i in range(n)],p) for j in range(n)]
    return [[cols[j][i] for j in range(n)] for i in range(n)]
