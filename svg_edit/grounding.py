"""Ground a noun phrase using frozen Unlimited-SVG embeddings and a role head."""
import re
import numpy as np

def words(s):
    return re.findall(r'[a-z]+',s.lower())


# An explicit vocabulary of component and direction aliases. No SVG stores
# these as new IDs; node selection always resolves to an existing group.
ALIASES = {
    'teaspoon':'spoon','bikes':'bicycle','bike':'bicycle','seat':'saddle',
    'canopy':'awning','pastry':'croissant','motif':'decoration','floral':'flower',
    'cottage':'house','lamp':'lantern','near':'foreground','back':'rear',
    'plume':'flame','finder':'viewfinder','optical':'viewfinder','gridlines':'gridline',
    'portholes':'porthole',
}
STOP={'the','on','of','a','only','that','in','to','at','two','by','pair','and'}
QUALITIES={'only','two','flaky','woven','striped','carrying','cylindrical','assembly','room','optical'}
def canonical(w):
    w=ALIASES.get(w,w)
    if w.endswith('s') and not w.endswith('ss'):w=w[:-1]
    return ALIASES.get(w,w)
def parts(s):
    s=re.sub(r"\b(?:grid|guide)[ -]lines?\b","gridline",s,flags=re.I)
    raw=words(s)
    # A container after "on the" describes the target's location. A
    # directional suffix still belongs to the target itself.
    for i in range(len(raw)-2):
        if raw[i:i+2]==['on','the'] and raw[i+2] not in ('left','right'):
            raw=raw[:i];break
    return [canonical(w) for w in raw if w not in STOP|QUALITIES]

class Ranker:
    def __init__(self,weights):
        with np.load(weights,allow_pickle=False) as d:
            self.vocab={w:i for i,w in enumerate(d['words'].tolist())}
            self.full=d['full'];self.projected=d['projected']
            self.w0,self.b0,self.w2,self.b2=[d[n] for n in ('w0','b0','w2','b2')]
    def rank(self,phrase,prompt,names):
        significant=[w for w in words(phrase) if w not in {'the','on','of','a','only','that','in','to','at','two'}]
        if not significant or any(w not in self.vocab for w in significant):
            return []
        seq=words(prompt)
        ix=[self.vocab[w] for w in seq if w in self.vocab]
        seq=[w for w in seq if w in self.vocab]
        if not ix:return []
        emb=self.projected[ix]
        padded=np.pad(emb,((2,2),(0,0)))
        x=np.concatenate([padded[i:i+len(ix)] for i in range(5)],axis=1)
        z=np.maximum(0,x@self.w0.T+self.b0)@self.w2.T+self.b2
        p=np.exp(z-z.max(axis=1,keepdims=True));p/=p.sum(axis=1,keepdims=True)
        idx=[i for i,w in enumerate(seq) if w in significant]
        if not idx:return []
        q=self.full[np.asarray(ix)[idx]]
        weights=.25+.75*p[idx,1]
        scores=[]
        for name in names:
            keys=words(name)
            if not keys or any(w not in self.vocab for w in keys):continue
            if any(a in significant and b in keys for a,b in [('left','right'),('right','left'),('upper','lower'),('lower','upper')]):continue
            k=self.full[[self.vocab[w] for w in keys]]
            sim=q@k.T
            score=(np.average(sim.max(axis=1),weights=weights)+sim.max(axis=0).mean())/2
            scores.append((float(score),name))
        return sorted(scores,reverse=True)
    def choose(self,phrase,prompt,names):
        ranked=self.rank(phrase,prompt,names)
        if not ranked:raise ValueError("phrase outside the exported vocabulary")
        terms=parts(phrase)
        if not terms:raise ValueError("empty target description")
        rare=set(terms)
        sides={'left':'right','right':'left','foreground':'rear','rear':'foreground','upper':'lower','lower':'upper'}
        enhanced=[]
        for cosine,name in ranked:
            keys=set(parts(name))
            if any(t in terms and opposite in keys for t,opposite in sides.items()):continue
            matched=rare & keys
            coverage=len(matched)/len(rare)
            head=terms[-1] in keys
            # Shared scene nouns such as "chart" and "lens" are weaker than
            # the requested part in "chart legend" and "lens cap".
            precision=len(matched)/max(1,len(keys))
            score=.31*cosine+.34*coverage+.17*head+.18*precision
            enhanced.append((score,cosine,coverage,head,name))
        enhanced.sort(reverse=True)
        if not enhanced:raise ValueError("no compatible component")
        score,cosine,coverage,head,name=enhanced[0]
        gap=score-enhanced[1][0] if len(enhanced)>1 else score
        qualified=(head and coverage>=.30) or coverage>=.80
        if qualified and score>=.44 and gap>=.085:return name
        if cosine>=.70 and gap>=.18 and not coverage:return name
        raise ValueError(f"uncertain component (score={score:.3f}, margin={gap:.3f})")
