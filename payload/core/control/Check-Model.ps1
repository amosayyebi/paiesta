# Router health is not equivalent to a model being loaded. Used by Control.ps1.
function GetModelState($s){
    try{
        $r=Invoke-RestMethod -Uri ('http://127.0.0.1:'+$s.Port+'/models') -TimeoutSec 2 -ErrorAction Stop
        $models=@($r.data|Where-Object {$_})
        $states=@($models|ForEach-Object {if($_.status -is [string]){$_.status}elseif($_.status){$_.status.value}}|Where-Object {$_})
        if($states -contains 'loaded'){return 'Loaded'}
        if($states -contains 'loading'){return 'Loading'}
        if(!$states.Count){return 'Unknown'}
        return 'Not loaded'
    }catch{return 'Unknown'}
}
